"""Compare a new response contract with an immutable opening source."""

import json
import unittest
from contextlib import ExitStack, redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from symposion.cli import main
from symposion.evaluation.dialogue import ablation, dataset, reliability
from symposion.evaluation.dialogue.archive import load_run
from symposion.evaluation.shared.digest import json_digest
from symposion.mas.runner import corpus_path
from symposion.models.client import ModelClient
from tests.fixtures.model import complete, provider
from tests.fixtures.responses import response


def priced(request):
    result = complete(request)
    result["usage"] = dict(prompt_tokens=10, completion_tokens=2)
    return result


class DialogueRegressionTests(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        root = Path(stack.enter_context(TemporaryDirectory()))
        self.data, self.base, self.new, self.out = [root / name for name in ("data", "base", "new", "out")]
        dataset.run(self.data)
        stack.enter_context(redirect_stdout(StringIO()))
        stack.enter_context(redirect_stderr(StringIO()))
        stack.enter_context(patch.object(ablation, "corpus_path", side_effect=lambda a, live: corpus_path(a, False)))
        self.calls = stack.enter_context(provider())

    def generate(self, *, fail_first=False, retries=0):
        def first(request):
            if fail_first and self.calls.call_count == 1:
                raise OSError("Opening failed")
            return priced(request)

        self.calls.side_effect = first
        with patch.object(ablation, "RESPONSE_CONTRACT", "previous"):
            ablation.run(self.data, self.base, live=True, suite="debates", opening_retries=retries)
        self.calls.reset_mock()
        self.calls.side_effect = priced

    def replay(self, *, resume=False):
        with patch.object(ablation.matched, "generate_openings", side_effect=AssertionError):
            return ablation.run(self.data, self.new, live=True, suite="debates", reuse_openings=self.base,
                                resume=resume)

    def test_reuse_first_success_without_generation_and_compare_only_speaker_costs(self):
        self.generate(fail_first=True, retries=1)
        original = load_run(self.base)
        with patch.object(ModelClient, "configure", side_effect=AssertionError):
            preview = ablation.run(self.data, suite="debates", reuse_openings=self.base)
        self.assertEqual(preview["opening_source"], original.opening_source())
        main(["evaluate", "dialogue-ablation", "--dataset", str(self.data), "--suite", "debates", "--live",
              "--reuse-openings", str(self.base), "--output", str(self.new)])
        calls = self.calls.call_count
        self.assertGreater(calls, 0)
        self.calls.reset_mock()
        again = self.replay(resume=True)
        self.assertEqual(again["debates"]["opening_attempts"], 0)
        self.assertEqual(again["total_usage"]["llm_calls"], calls)
        self.assertEqual(load_run(self.base).digest, original.digest)
        with patch.object(ModelClient, "configure", side_effect=AssertionError):
            main(["evaluate", "dialogue-reliability", "--run", str(self.new), "--baseline", str(self.base),
                  "--output", str(self.out)])
        self.calls.assert_not_called()
        report = json.loads((self.out / "summary.json").read_text())
        comparison = report["regression"]
        self.assertEqual(report["openings"]["turns"], 0)
        self.assertEqual(comparison["paired_debates"], {"both_completed": 18})
        self.assertEqual(comparison["shared_response_slots"]["count"], 72)
        self.assertEqual(comparison["candidate"]["repair_policy"], "joint_draft_v1")
        self.assertTrue(all(item["passed"] for item in comparison["targets"].values()))
        for group in ("baseline", "candidate"):
            self.assertEqual(comparison[group]["usage"]["llm_calls"], calls)
            self.assertEqual(comparison[group]["usage"]["tokens"], calls * 12)
            self.assertEqual(comparison[group]["tokens_per_commit"], calls * 12 / 72)
        pairs = (self.out / "per_trial.jsonl").read_text()
        self.assertEqual(len(pairs.splitlines()), 18)
        self.assertNotIn("question", pairs)
        self.assertNotIn("reason", pairs)
        self.assertTrue(all(json.loads(s)["delta"]["tokens"] == 0 for s in pairs.splitlines()))

    def test_failed_replies_are_never_resampled_and_later_rounds_are_missing(self):
        self.generate()

        def bad_endorsements(request):
            fields = request["tools"][0]["function"]["parameters"]["properties"]
            if set(fields) == {"endorsements"}:
                # Both conflicts are exposed. The speaker still refuses to withdraw one.
                return response("answer", endorsements=dict(claim_1=False, claim_2=True))
            result = priced(request)
            fn = result["choices"][0]["message"]["tool_calls"][0]["function"]
            if fn["name"] == "answer":
                args = json.loads(fn["arguments"])
                if "draft" in args:
                    first = args["draft"][0]
                    first["endorse"] = True
                    args["draft"].insert(1, dict(first, text="Another textual report."))
                    args["draft"][-1]["support"][0]["premises"] = [1, 2]
                    fn["arguments"] = json.dumps(args)
            return result

        self.calls.side_effect = bad_endorsements
        self.replay()
        self.calls.reset_mock()
        self.replay(resume=True)
        self.calls.assert_not_called()
        results = reliability.run(run_dir=self.new, baseline=self.base)["regression"]
        # A and B need cited drafts. C can still complete the scripted short clarifications.
        self.assertEqual(results["paired_debates"], {"lost": 12, "both_completed": 6})
        self.assertTrue(all(check["passed"] is False for check in results["targets"].values()))
        self.assertEqual(results["shared_response_slots"]["count"], 48)
        self.assertEqual(results["shared_response_slots"]["baseline_only"], 24)
        self.assertEqual(results["candidate"]["responses"]["final_errors"], {"endorsement": 24})
        self.assertEqual(results["candidate"]["endorsement_rules"]["final"], {"ineligible_claim": 24})
        scope = results["candidate"]["responses"]["by_correction_scope"]["endorsements"]
        self.assertEqual(scope["failed_after_correction"], 24)
        self.assertEqual(results["candidate"]["responses"]["committed"], 24)
        self.assertEqual(results["candidate"]["by_round"]["3"]["turns"], 12)
        self.assertIsNone(results["candidate"]["usage"]["tokens"])
        self.assertIsNone(results["candidate"]["tokens_per_commit"])

    def test_opening_blocks_and_interrupted_trials_do_not_count_as_attempts(self):
        self.generate(fail_first=True)
        report = self.replay()
        self.assertEqual(report["debates"]["trials"], {"blocked_opening": 3, "completed": 15})
        (self.new / "records" / "D01-2-A.json").rename(self.out)
        with self.assertRaises(FileNotFoundError):
            reliability.run(run_dir=self.new)
        result = reliability.run(run_dir=self.new, baseline=self.base)
        self.assertEqual(result["debates"]["completed"], 14)
        regression = result["regression"]
        self.assertEqual(regression["candidate"]["debates"],
                         dict(planned=18, attempted=14, completed=14, missing=1, blocked=3, completion_rate=1))
        self.assertEqual(regression["paired_debates"], {"both_completed": 14, "unpaired": 4})
        self.assertTrue(all(item["passed"] is None for item in regression["targets"].values()))

    def test_incompatible_inputs_fail_before_any_new_calls(self):
        self.generate()
        for suite, retries in (("all", 0), ("controls", 0), ("debates", 1)):
            with self.assertRaisesRegex(ValueError, "Reusing openings"):
                ablation.run(self.data, self.new, live=True, suite=suite, opening_retries=retries,
                             reuse_openings=self.base)
        with self.assertRaisesRegex(ValueError, "Comparing a baseline"):
            reliability.run(transcript=self.base, baseline=self.base)
        with self.assertRaisesRegex(ValueError, "verified baseline"):
            reliability.run(run_dir=self.base, baseline=self.base)
        with patch("symposion.knowledge.corpus.Corpus.fingerprint", return_value="changed"):
            with self.assertRaisesRegex(ValueError, "profiles and corpora"):
                self.replay()
        self.calls.assert_not_called()
        self.assertFalse(self.new.exists())

    def test_even_resealed_records_must_preserve_beliefs_citations_and_the_exact_openings(self):
        self.generate()
        self.replay()
        self.calls.reset_mock()
        path = self.new / "records" / "D01-1-A.json"
        original = path.read_text()
        signature = json_digest(json.loads((self.new / "manifest.json").read_text()))
        for fault, reason in (("opening", "Mismatched opening"), ("revision", "Unconfirmed belief"),
                              ("citation", "differs from the publication"), ("read", "without a recorded read")):
            with self.subTest(fault=fault):
                rows = json.loads(original)["result"]
                if fault == "opening":
                    rows[0]["beliefs_after"][0]["claim"] = "Changed opening"
                elif fault == "revision":
                    rows[2]["beliefs_after"][0]["claim"] = "Unconfirmed"
                elif fault == "citation":
                    rows[2]["result"]["answer"]["citations"] = ["never_read"]
                else:
                    rows[2]["result"]["metrics"]["actions"] = ["search", "answer"]
                path.write_text(json.dumps(dict(result=rows, digest=json_digest([signature, path.stem, rows]))))
                with self.assertRaisesRegex(ValueError, reason):
                    reliability.run(run_dir=self.new, baseline=self.base, output=self.out)
        self.calls.assert_not_called()
        self.assertFalse(self.out.exists())
