"""Paired graph experiments use one shared context and never publish or grade a reply."""

import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from symposion.cli import main
from symposion.evaluation.dialogue import ablation, dataset, graphs
from symposion.evaluation.dialogue.diagnostics import failure_code
from symposion.mas.runner import corpus_path
from symposion.models.client import ModelClient
from tests.evaluation.test_dialogue_ablation import respond
from tests.fixtures.debates import draft_args
from tests.fixtures.model import complete, provider
from tests.fixtures.responses import response


def submit(request):
    ctx = json.loads(request["messages"][-1]["content"])
    fields = request["tools"][0]["function"]["parameters"]["properties"]
    if "point" in fields:
        fn = complete(request)["choices"][0]["message"]["tool_calls"][0]["function"]
        args = json.loads(fn["arguments"])
        if "endorse_response" not in fields:
            del args["endorse_response"]
    else:
        key = ctx["citable_passage_ids"][0]
        args = draft_args("A public answer.", key, None, addressed_to=ctx["peer_reading"]["sender_id"])
        if "observation" in fields["draft"]["items"]["anyOf"][0]["properties"]["role"]["enum"]:
            args["draft"][1].pop("endorse")
            args["draft"].append(dict(role="observation", basis="textual", text="A detail.",
                                      citations=[key], support=[]))
    call = response("answer", **args)
    call["usage"] = dict(prompt_tokens=10, completion_tokens=3)
    return call


class GraphComparisonTests(unittest.TestCase):
    def setUp(self):
        tmp = Path(self.enterContext(TemporaryDirectory()))
        self.data, self.out, self.archive = tmp / "dataset", tmp / "run", tmp / "matched"
        dataset.run(self.data)
        self.enterContext(redirect_stdout(StringIO()))
        self.enterContext(redirect_stderr(StringIO()))

    def test_offline_compiles_both_requests_without_a_provider(self):
        with patch.object(ModelClient, "configure", side_effect=AssertionError):
            main(["evaluate", "dialogue-graphs", "--dataset", str(self.data), "--output", str(self.out)])
        manifest = json.loads((self.out / "preview.json").read_text())
        self.assertEqual(manifest["pairs_by_evidence"], dict(none=5, fixture=4))
        self.assertEqual(manifest["max_calls"], 36)
        tasks = manifest["schedule"]
        self.assertEqual([t["mode"] for t in tasks[:4]], ["strict", "relaxed", "relaxed", "strict"])
        for a, b in zip(tasks[::2], tasks[1::2], strict=True):
            self.assertEqual(a["context_digest"], b["context_digest"])
            self.assertNotEqual(a["request_digest"], b["request_digest"])

    def test_only_public_outputs_are_saved_and_no_attempt_is_resampled(self):
        with provider() as calls:
            calls.side_effect = submit
            report = graphs.run(self.data, self.out, live=True, workers=3)
            self.assertEqual(report["paired_final"], {"both": 9})
            self.assertEqual(set(report["by_revision"]), {"retain"})
            self.assertEqual(report["total_usage"]["tokens"], 18 * 13)
            self.assertEqual(report["by_mode"]["relaxed"]["with_observations"], 4)
            self.assertEqual(report["by_mode"]["relaxed"]["with_unknown"], 4)
            self.assertEqual(report["by_mode"]["relaxed"]["without_thesis"], 5)
            self.assertEqual(report["by_mode"]["strict"]["without_thesis"], 0)
            self.assertEqual(graphs.run(self.data, self.out, live=True, resume=True), report)
            self.assertEqual(calls.call_count, 18)
            path = self.out / "manifest.json"
            manifest = json.loads(path.read_text())
            manifest["repair_policy"] = "changed"
            path.write_text(json.dumps(manifest))
            with self.assertRaisesRegex(ValueError, "Resume requires"):
                graphs.run(self.data, self.out, live=True, resume=True)
            self.assertEqual(calls.call_count, 18)
        files = "".join(p.read_text() for p in self.out.rglob("*") if p.is_file())
        self.assertNotIn("Keep the opening position.", files)
        self.assertIn("A public answer.", files)

    def test_two_call_cap_and_paired_denominators_even_for_failed_replies(self):
        def invalid(request):
            if "repair" in json.loads(request["messages"][-1]["content"]):
                return response("answer", questions=[])
            return response("answer", unexpected="Never persist rejected data")

        with provider() as calls:
            calls.side_effect = invalid
            report = graphs.run(self.data, self.out, live=True)
            self.assertEqual(report["paired_final"], {"neither": 9})
            self.assertEqual(report["total_usage"]["llm_calls"], 36)
            self.assertEqual(graphs.run(self.data, self.out, live=True, resume=True), report)
            self.assertEqual(calls.call_count, 36)
        self.assertNotIn("Never persist", (self.out / "per_attempt.jsonl").read_text())

    def test_a_joint_repair_is_distinct_from_an_isolated_decision_or_structure_error(self):
        def recover(request):
            ctx = json.loads(request["messages"][-1]["content"])
            if not ctx["citable_passage_ids"]:
                return submit(request)
            passage = ctx["citable_passage_ids"][0]
            draft = draft_args("Claim.", passage, None, addressed_to=ctx["peer_reading"]["sender_id"])
            if "repair" in ctx:
                return response("answer", draft=draft["draft"])
            draft["draft"][1].pop("endorse")
            draft["draft"].append(draft["draft"][0].copy())
            return response("answer", **draft)

        with provider() as calls:
            calls.side_effect = recover
            by_mode = graphs.run(self.data, self.out, live=True)["by_mode"]
        self.assertEqual(by_mode["strict"]["joint_repairs"], 4)
        self.assertEqual(by_mode["strict"]["joint_recovered"], 4)
        self.assertEqual(by_mode["relaxed"]["joint_repairs"], 0)
        self.assertEqual(by_mode["relaxed"]["recovered"], 4)
        self.assertEqual(failure_code("InvalidAnswer: Use $revision with a boolean endorsement decision"),
                         "revision_binding")

    def test_verified_archive_holds_history_and_decisions_without_current_answer_leakage(self):
        def books(key, live):
            return corpus_path(key, False)

        with provider() as calls, patch.object(ablation, "corpus_path", books), patch.object(graphs, "corpus_path", books):
            calls.side_effect = respond
            ablation.run(self.data, self.archive, live=True, suite="debates")
            calls.reset_mock()
            preview = graphs.run(self.data, self.out, run_dir=self.archive)
            calls.assert_not_called()
            self.assertEqual(preview["pairs"], 9 + 72)
            plan = json.loads((self.out / "preview.json").read_text())
            tasks = [t for t in plan["schedule"] if t["source"] == "archive"]
            self.assertEqual({t["round"] for t in tasks}, {2, 3})
            self.assertEqual({t["evidence"] for t in tasks}, {"none"})
            path = self.archive / "records" / "D01-1-A.json"
            record = json.loads(path.read_text())
            record["result"][2]["result"]["decision"]["goal"] = "changed"
            path.write_text(json.dumps(record))
            with self.assertRaisesRegex(ValueError, "Changed trial record"):
                graphs.run(self.data, run_dir=self.archive)
            calls.assert_not_called()
