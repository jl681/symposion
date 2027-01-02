"""Fixed, paired draft submissions share evidence and a hard two-call cap."""

import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from symposion.cli import main
from symposion.evaluation.dialogue import dataset, drafts
from symposion.models.client import ModelClient
from tests.fixtures.debates import draft_args
from tests.fixtures.model import provider
from tests.fixtures.responses import response


def submission(request):
    ctx = json.loads(request["messages"][-1]["content"])
    args = draft_args("Do not save this claim.", ctx["citable_passage_ids"][0], None,
                      addressed_to=ctx["peer_reading"]["sender_id"], endorse=True)
    fields = request["tools"][0]["function"]["parameters"]["properties"]
    if "stance" in fields["draft"]["items"].get("properties", {}):
        source, thesis = args["draft"]
        source["stance"] = source.pop("basis")
        thesis["stance"] = "endorse_" + thesis.pop("basis")
        del thesis["endorse"]
    return response("answer", **args)


class DraftComparisonTests(unittest.TestCase):
    def setUp(self):
        folder = Path(self.enterContext(TemporaryDirectory()))
        self.source, self.out = folder / "dataset", folder / "run"
        dataset.run(self.source)
        self.enterContext(redirect_stdout(StringIO()))
        self.enterContext(redirect_stderr(StringIO()))

    def test_offline_preview_and_live_requirements(self):
        with patch.object(ModelClient, "configure") as configure:
            main(["evaluate", "dialogue-drafts", "--dataset", str(self.source), "--output", str(self.out)])
            with self.assertRaisesRegex(ValueError, "output"):
                drafts.run(self.source, live=True)
            configure.assert_not_called()
        preview = json.loads((self.out / "preview.json").read_text())
        self.assertEqual((preview["pairs"], preview["tasks"], preview["max_calls"]), (9, 18, 36))
        self.assertEqual([r["mode"] for r in preview["schedule"][:4]], ["v5", "tagged", "tagged", "v5"])

    def test_pairs_use_same_context_and_no_label_or_answer_is_saved(self):
        with provider() as calls:
            calls.side_effect = submission
            report = drafts.run(self.source, self.out, live=True)
            self.assertEqual(report["paired_first_pass"], {"both": 9})
            self.assertEqual(report["total_usage"]["llm_calls"], 18)
            for i in range(0, 18, 2):
                a, b = [call.args[0] for call in calls.call_args_list[i:i+2]]
                self.assertEqual(a["messages"][1:], b["messages"][1:])
                self.assertNotIn("criterion", json.dumps(a))
                self.assertEqual({"anyOf" in r["tools"][0]["function"]["parameters"]
                                  ["properties"]["draft"]["items"] for r in (a, b)}, {True, False})
            self.assertEqual(drafts.run(self.source, self.out, live=True, resume=True), report)
            path = self.out / "manifest.json"
            manifest = json.loads(path.read_text())
            self.assertEqual(manifest.pop("repair_policy"), "joint_draft_v1")
            path.write_text(json.dumps(manifest))
            with self.assertRaisesRegex(ValueError, "repair policy"):
                drafts.run(self.source, self.out, live=True, resume=True)
            self.assertEqual(calls.call_count, 18)
        for file in self.out.rglob("*"):
            if file.is_file():
                self.assertNotIn("Do not save this claim.", file.read_text())

    def test_stance_claim_retry_and_unrecoverable_missing_decisions(self):
        def invalid(request):
            ctx = json.loads(request["messages"][-1]["content"])
            if "repair" in ctx:
                repair = ctx["repair"]
                if repair["field"] == "claim":
                    claim = repair["previous"]["draft"][1]
                    return response("answer", claim=dict(claim, stance="consider_interpretation"))
                return response("answer", endorse="SECRET")
            call = submission(request)
            fn = call["choices"][0]["message"]["tool_calls"][0]["function"]
            args = json.loads(fn["arguments"])
            thesis = args["draft"][1]
            del thesis["stance" if "stance" in thesis else "endorse"]
            return response("answer", **args)

        with provider() as calls:
            calls.side_effect = invalid
            report = drafts.run(self.source, self.out, live=True)
            self.assertEqual(report["paired_first_pass"], {"neither": 9})
            self.assertEqual(report["paired_final"], {"only_tagged": 9})
            self.assertEqual(calls.call_count, 36)
            self.assertEqual(drafts.run(self.source, self.out, live=True, resume=True), report)
            self.assertEqual(calls.call_count, 36)
        self.assertEqual(report["by_format"]["v5"]["draft_issues"]["affected_claims"], {"missing_decision": 9})
        self.assertEqual(report["by_format"]["tagged"]["draft_issues"]["affected_claims"], {"missing_stance": 9})
        self.assertNotIn("SECRET", (self.out / "per_attempt.jsonl").read_text())

    def test_conflicting_calls_then_invalid_answer_never_send_a_third_request(self):
        def bad(request):
            call = response("answer", draft=[], questions=[])
            if "conflicting calls" not in request["messages"][0]["content"]:
                call["choices"][0]["message"]["tool_calls"] *= 2
            return call

        with provider() as calls:
            calls.side_effect = bad
            report = drafts.run(self.source, self.out, live=True)
            self.assertEqual(calls.call_count, 36)
            self.assertEqual(report["paired_final"], {"neither": 9})
            self.assertEqual(report["by_format"]["tagged"]["first_errors"], {"conflicting_calls": 9})

    def test_request_failures_stay_in_denominator_without_leaking_details(self):
        with provider() as calls:
            calls.side_effect = OSError("SECRET")
            report = drafts.run(self.source, self.out, live=True)
        self.assertEqual(report["paired_final"], {"neither": 9})
        self.assertEqual(report["total_usage"]["request_errors"], 18)
        self.assertEqual(report["by_format"]["v5"]["first_pass_rate"], 0)
        self.assertNotIn("SECRET", (self.out / "per_attempt.jsonl").read_text())
