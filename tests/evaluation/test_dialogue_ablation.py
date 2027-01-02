import json
import unittest
from collections import Counter, defaultdict
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from symposion.cli import main
from symposion.evaluation.dialogue import ablation, dataset
from symposion.evaluation.dialogue.report import run as audit
from symposion.mas.runner import corpus_path
from symposion.models.client import ModelClient
from tests.fixtures.model import complete, provider


def respond(request):
    result = complete(request)
    result["usage"] = dict(prompt_tokens=10, completion_tokens=2)
    fn = result["choices"][0]["message"]["tool_calls"][0]["function"]
    if fn["name"] == "answer":
        args = json.loads(fn["arguments"])
        context = json.loads(request["messages"][-1]["content"])
        if "point" not in args and "draft" not in args:
            raise AssertionError("All cited trial responses must use the same draft format")
        if "draft" in args and "peer_reading" in context:
            reading = context["peer_reading"]
            if "target_refs" in args:
                raise AssertionError("A selected focus should already be bound")
            for question in args["questions"]:
                question["addressed_to"] = reading["sender_id"]
            fn["arguments"] = json.dumps(args)
    return result


class DialogueAblationTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.source = Path(tmp.name) / "dataset"
        self.out = Path(tmp.name) / "run"
        dataset.run(self.source)
        for cm in (redirect_stdout(StringIO()), redirect_stderr(StringIO()),
                   patch.object(ablation, "corpus_path", side_effect=lambda a, live: corpus_path(a, False))):
            cm.__enter__()
            self.addCleanup(cm.__exit__, None, None, None)

    def rows(self, filename):
        return list(map(json.loads, (self.out / filename).read_text().splitlines()))

    def test_preview_never_configures_a_model(self):
        with patch.object(ModelClient, "configure") as configure:
            main(["evaluate", "dialogue-ablation", "--dataset", str(self.source), "--output", str(self.out)])
            configure.assert_not_called()
        report = json.loads((self.out / "preview.json").read_text())
        self.assertEqual(report["schedule"]["debates_planned"], 18)
        self.assertEqual(report["controls"]["paired_acts"], 5)
        self.assertEqual(report["controls"]["fixed_replies"], 14)
        self.assertEqual(report["controls"]["max_target_replies"], 30)

    def test_blocks_compare_three_policies_and_preserve_the_original_search(self):
        with provider() as calls:
            calls.side_effect = respond
            report = ablation.run(self.source, self.out, live=True, suite="debates", workers=3)
            self.assertEqual(report["debates"]["complete_blocks"], 6)
            self.assertEqual(report["debates"]["committed_responses"], 72)
            self.assertEqual(report["debates"]["selector_attempts"], 24)
            self.assertEqual(report["debates"]["act_aware_modes"], {"dialogue": 24})
            self.assertEqual(report["total_usage"]["llm_calls"], calls.call_count)
            self.assertEqual(report["total_usage"]["tokens"], calls.call_count * 12)
            self.assertEqual(sum(c.args[0]["tools"][0]["function"]["name"] == "select_target"
                                 for c in calls.call_args_list), 24)
            calls.reset_mock()
            again = ablation.run(self.source, self.out, live=True, suite="debates", resume=True)
            self.assertEqual(report, again)
            calls.assert_not_called()
            path = self.out / "manifest.json"
            manifest = json.loads(path.read_text())
            self.assertEqual(manifest["response_contract"], "argument_draft_v5")
            self.assertEqual(manifest["repair_policy"], "joint_draft_v1")
            path.write_text(json.dumps({k: v for k, v in manifest.items() if k != "repair_policy"}))
            with self.assertRaisesRegex(ValueError, "repair policy"):
                ablation.run(self.source, self.out, live=True, suite="debates", resume=True)
            for prior in ("argument_draft_v4", "argument_draft_v3", "argument_draft_v2", "argument_draft_v1",
                          "runtime_binding_v1", None):
                old = manifest.copy()
                if prior is None:
                    del old["response_contract"]
                else:
                    old["response_contract"] = prior
                path.write_text(json.dumps(old))
                with self.assertRaisesRegex(ValueError, "Resume requires"):
                    ablation.run(self.source, self.out, live=True, suite="debates", resume=True)
            path.write_text(json.dumps(manifest))
            calls.assert_not_called()
        openings = {o["opening_id"]: o["opening_digest"] for o in self.rows("openings.jsonl")}
        self.assertEqual(len(openings), 6)
        for trial in self.rows("per_trial.jsonl"):
            self.assertEqual(trial["opening_digest"], openings[trial["opening_id"]])
            name = "transcripts/" + trial["id"] + ".jsonl"
            rows = self.rows(name)
            self.assertTrue(all(r["explicit_targets"] for r in rows))
            self.assertEqual(audit(transcript=self.out / name)["dialogue"], trial["dialogue"])
            for r in rows[2:]:
                metrics = r["result"]["metrics"]
                self.assertNotIn("fixed_passage_ids", metrics)
                self.assertEqual("search" in metrics["actions"], trial["policy"] != "C")
                self.assertEqual(metrics["target_selection"]["llm_calls"],
                                 int(trial["policy"] != "A" and r["round_id"] == 3))

    def test_failed_opening_blocks_one_group_and_retry_never_replaces_a_failed_reply(self):
        def fail_first(request):
            if calls.call_count == 1:
                raise OSError("simulated request failure")
            return respond(request)

        with provider() as calls:
            calls.side_effect = fail_first
            first = ablation.run(self.source, self.out, live=True, suite="debates")["debates"]
            self.assertEqual(first["trials"], {"blocked_opening": 3, "completed": 15})
            self.assertEqual(first["usage"]["llm_calls"], calls.call_count)
            calls.reset_mock()

            def fail_first_reply(request):
                if request["tools"][0]["function"]["name"] == "read_peer" and not failures:
                    failures.append(True)
                    raise OSError("simulated peer reading failure")
                return respond(request)

            failures = []
            calls.side_effect = fail_first_reply
            second = ablation.run(self.source, self.out, live=True, suite="debates",
                                  resume=True, opening_retries=2)["debates"]
            self.assertEqual(second["opening_attempts"], 7)
            self.assertEqual(second["trials"], {"agent_failure": 1, "completed": 17})
            self.assertEqual(second["debates_failed_by_round"], {"2": 1})
            self.assertEqual(second["committed_responses"], 68)
            self.assertEqual(second["speaker_failures"], {"OSError": 1})
            self.assertEqual(second["usage"]["llm_calls"], first["usage"]["llm_calls"] + calls.call_count)
            openings = self.rows("openings.jsonl")
            self.assertEqual([o["complete"] for o in openings[:2]], [False, True])
            self.assertEqual(openings[1]["record_id"], openings[0]["record_id"] + "-retry-1")
            calls.reset_mock()
            again = ablation.run(self.source, self.out, live=True, suite="debates", resume=True)
            self.assertEqual(second, again["debates"])
            calls.assert_not_called()

    def test_resume_rejects_a_changed_manifest_or_record_before_generation(self):
        manifest = {"dataset_digest": "abc"}
        journal = ablation.Journal(self.out, manifest, False)
        journal.get("attempt", lambda: {"error": "recorded"})
        with self.assertRaises(FileExistsError):
            ablation.Journal(self.out, manifest, False)
        with self.assertRaisesRegex(ValueError, "Resume requires"):
            ablation.Journal(self.out, {"dataset_digest": "changed"}, True)
        path = journal.directory / "attempt.json"
        path.write_text(path.read_text().replace("recorded", "edited"))
        with self.assertRaisesRegex(ValueError, "Changed trial record"):
            ablation.Journal(self.out, manifest, True)

    def test_fixed_moves_and_distinct_target_continuations(self):
        decisions = Counter()
        with provider() as calls:
            calls.side_effect = respond
            report = ablation.run(self.source, self.out, live=True, suite="controls")["controls"]
            self.assertEqual(report["usage"]["llm_calls"], calls.call_count)
            for call in calls.call_args_list:
                prompt = str(call.args[0])
                for private in ("preferred_acts", "score_scope", "trial_id", "criterion", "decision_digest"):
                    self.assertNotIn(private, prompt)
            # With one worker the fixed scenarios precede the target controls.
            for call in calls.call_args_list[:report["fixed_replies"]]:
                request = call.args[0]
                context = json.loads(request["messages"][-1]["content"])
                key = [context[name] for name in ("peer_reading", "dialogue_decision", "belief_revision")]
                decisions[json.dumps([request["messages"][1:-1], key], sort_keys=True)] += 1
        self.assertEqual(Counter(decisions.values()), {1: 4, 2: 5})
        self.assertEqual(report["complete_act_pairs"], 5)
        self.assertEqual(report["complete_order_pairs"], 12)
        self.assertEqual(report["fixed_errors"] + report["target_errors"] + report["selection_errors"], 0)
        pairs = defaultdict(list)
        for row in self.rows("act_replies.jsonl"):
            self.assertEqual(row["result"]["target_refs"], [row["focus"]["ref_id"]])
            self.assertEqual(bool(row["result"]["citations"]), row["mode"] == "cited")
            pairs[row["pair"]].append(row["decision_digest"])
        self.assertEqual(Counter(len(v) for v in pairs.values()), {1: 4, 2: 5})
        self.assertTrue(all(len(set(v)) == 1 for v in pairs.values()))
        expected = set()
        for row in self.rows("selections.jsonl"):
            for field in ("result", "reference", "previous"):
                expected.add((row["id"], row[field]))
        replies = self.rows("target_replies.jsonl")
        self.assertCountEqual([(r["id"], r["target_message_id"]) for r in replies], expected)
        self.assertEqual(report["selections"], 24)
        self.assertLessEqual(len(replies), 30)
