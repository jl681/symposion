"""Exercise revision placement with real archive, request and journal code and a local speaker."""

import json
import shutil
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from symposion.cli import main
from symposion.evaluation.dialogue import ablation, dataset, graphs, revisions
from symposion.evaluation.shared.digest import json_digest
from symposion.mas.runner import corpus_path
from symposion.models.client import ModelClient
from tests.evaluation.test_dialogue_ablation import respond
from tests.evaluation.test_dialogue_graphs import submit
from tests.fixtures.debates import draft_args
from tests.fixtures.model import provider
from tests.fixtures.responses import response


STATEMENT = "Choice must remain possible."
PRIVATE = "Unpublished deliberation about choice."


def with_change(request):
    reply = respond(request)
    fn = reply["choices"][0]["message"]["tool_calls"][0]["function"]
    args = json.loads(fn["arguments"])
    ctx = json.loads(request["messages"][-1]["content"])
    if fn["name"] == "revise_belief" and ctx["reading"]["message_id"] == "1-epicurus":
        args.update(operation="narrow", statement=STATEMENT, reason=PRIVATE)
    if fn["name"] == "answer" and ctx.get("belief_revision", {}).get("statement"):
        args["draft"][-1]["text"] = "$revision"
    fn["arguments"] = json.dumps(args)
    return reply


def local_books(agent, live):
    return corpus_path(agent, False)


class RevisionExperimentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        root = Path(tmp.name)
        cls.data, cls.archive, cls.p1 = root / "data", root / "archive", root / "graphs"
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()), provider() as calls, \
                patch.object(ablation, "corpus_path", local_books), patch.object(graphs, "corpus_path", local_books):
            dataset.run(cls.data)
            calls.side_effect = with_change
            ablation.run(cls.data, cls.archive, live=True, suite="debates")
            # Fail all controls on the first topic. Each must still get a counterpart.
            first = None

            def control(request):
                nonlocal first
                ctx = json.loads(request["messages"][-1]["content"])
                if not ctx["belief_revision"]["statement"]:
                    return submit(request)
                if first is None:
                    first = ctx["question"]
                if first == ctx["question"]:
                    return response("answer", unexpected="rejected control")
                return with_change(request)

            calls.side_effect = control
            graphs.run(cls.data, cls.p1, run_dir=cls.archive, live=True)

    def setUp(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        self.out = root / "output"
        self.enterContext(redirect_stdout(StringIO()))
        self.enterContext(redirect_stderr(StringIO()))
        self.enterContext(patch.object(graphs, "corpus_path", local_books))

    def test_preview_reads_the_saved_strict_controls_including_failures(self):
        with patch.object(ModelClient, "configure", side_effect=AssertionError):
            main(["evaluate", "dialogue-revisions", "--dataset", str(self.data), "--run", str(self.archive),
                  "--baseline", str(self.p1), "--output", str(self.out)])
        preview = json.loads((self.out / "preview.json").read_text())
        self.assertEqual(preview["operations"], {"narrow": 18})
        self.assertEqual(preview["max_new_calls"], 36)
        self.assertEqual(preview["baseline"]["valid"], 12)
        self.assertEqual({t["mode"] for t in preview["schedule"]}, {"separate"})
        self.assertNotIn(PRIVATE, str(preview))

    def test_only_the_separate_arm_runs_and_the_publication_excludes_private_fields(self):
        def speaker(request):
            ctx = json.loads(request["messages"][-1]["content"])
            self.assertEqual(ctx["belief_revision"]["reason"], PRIVATE)
            self.assertNotIn("$revision", str(request["tools"]))
            self.assertEqual([t["function"]["name"] for t in request["tools"]], ["answer"])
            args = draft_args("This consequence requires agency.", ctx["citable_passage_ids"][0], None)
            return response("answer", **args)

        with provider() as calls:
            calls.side_effect = speaker
            report = revisions.run(self.data, self.archive, self.p1, self.out, live=True, workers=3)
            self.assertEqual(report["paired_final"], {"both": 12, "only_separate": 6})
            self.assertEqual(report["verified_public_statements"], 18)
            self.assertEqual(report["repeated_statement_in_graph"], 0)
            self.assertEqual(report["new_usage"]["llm_calls"], 18)
            self.assertFalse(report["semantic_support_evaluated"])
            with patch.object(ModelClient, "configure", side_effect=AssertionError):
                self.assertEqual(revisions.run(self.data, self.archive, self.p1, self.out, live=True, resume=True), report)
            self.assertEqual(calls.call_count, 18)
        rows = [json.loads(line) for line in (self.out / "per_attempt.jsonl").read_text().splitlines()]
        for control, candidate in zip(rows[::2], rows[1::2], strict=True):
            self.assertEqual(control["mode"], "strict")
            self.assertEqual(control["context_digest"], candidate["context_digest"])
            self.assertNotEqual(control["request_digest"], candidate["request_digest"])
            self.assertEqual(candidate["public_revision"], dict(
                sender_id=candidate["speaker"], operation="narrow", statement=STATEMENT,
                target_message_id=candidate["target"], focus_ref=candidate["focus"]))
            self.assertFalse(candidate["answer"]["endorsed_refs"])
        self.assertNotIn(PRIVATE, "".join(p.read_text() for p in self.out.rglob("*") if p.is_file()))

    def test_rejected_candidates_never_publish_or_resample_a_proposal(self):
        with provider() as calls:
            calls.side_effect = lambda request: response("answer", unexpected="rejected draft")
            report = revisions.run(self.data, self.archive, self.p1, self.out, live=True)
            self.assertEqual(report["paired_final"], {"only_strict": 12, "neither": 6})
            self.assertEqual(report["verified_public_statements"], 0)
            self.assertEqual(revisions.run(self.data, self.archive, self.p1, self.out, live=True, resume=True), report)
            self.assertEqual(calls.call_count, report["max_new_calls"])
        for record in (self.out / "records").glob("*.json"):
            result = json.loads(record.read_text())["result"]
            self.assertIsNone(result["answer"])
            self.assertIsNone(result["public_revision"])
            self.assertNotIn("rejected draft", str(result))

    def test_changed_control_or_schedule_stops_before_configuring_a_provider(self):
        altered = self.out.parent / "altered"
        shutil.copytree(self.p1, altered)
        path = next((altered / "records").glob("D*-r2-epictetus-strict.json"))
        entry = json.loads(path.read_text())
        entry["result"]["context_digest"] = "different"
        path.write_text(json.dumps(entry))
        with patch.object(ModelClient, "configure", side_effect=AssertionError):
            with self.assertRaisesRegex(ValueError, "Changed trial record"):
                revisions.run(self.data, self.archive, altered, self.out, live=True)
            manifest = altered / "manifest.json"
            manifest.write_text(json.dumps(dict(json.loads(manifest.read_text()), model="other")))
            with self.assertRaisesRegex(ValueError, "same P1 schedule"):
                revisions.run(self.data, self.archive, altered, self.out, live=True)

    def test_replay_rejects_a_substituted_public_statement_even_with_a_new_digest(self):
        with provider() as calls:
            calls.side_effect = submit
            revisions.run(self.data, self.archive, self.p1, self.out, live=True)
            manifest = json.loads((self.out / "manifest.json").read_text())
            # An unfinished first task must not run before the last saved statement is checked.
            records = self.out / "records"
            (records / (manifest["schedule"][0]["pair"] + "-separate.json")).unlink()
            path = records / (manifest["schedule"][-1]["pair"] + "-separate.json")
            entry = json.loads(path.read_text())
            entry["result"]["public_revision"]["statement"] = "Forged."
            entry["digest"] = json_digest([json_digest(manifest), path.stem, entry["result"]])
            path.write_text(json.dumps(entry))
            calls.reset_mock()
            with patch.object(ModelClient, "configure", side_effect=AssertionError), \
                    self.assertRaisesRegex(ValueError, "Public statement differs"):
                revisions.run(self.data, self.archive, self.p1, self.out, live=True, resume=True)
            calls.assert_not_called()
            path.unlink()
            report = revisions.run(self.data, self.archive, self.p1, self.out, live=True, resume=True)
            self.assertEqual(calls.call_count, 2)
            self.assertEqual(report["verified_public_statements"], 18)
