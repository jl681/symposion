"""Decision traces retain interrupted turns and keep the comparison key out of grading inputs."""

import json
import shutil
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from symposion.cli import main
from symposion.evaluation.dialogue import ablation, acts, beliefs, dataset, graphs, revisions, traces
from symposion.evaluation.shared.digest import json_digest
from symposion.models.client import ModelClient
from tests.evaluation.test_dialogue_graphs import submit
from tests.evaluation.test_dialogue_revisions import PRIVATE, STATEMENT, local_books, with_change
from tests.fixtures.model import provider
from tests.fixtures.responses import response


def rewrite_record(path, edit):
    """Refresh the outer digest to exercise semantic consistency checks as well."""
    signature = json_digest(json.loads((path.parents[1] / "manifest.json").read_text()))
    record = json.loads(path.read_text())
    edit(record["result"])
    record["digest"] = json_digest([signature, path.stem, record["result"]])
    path.write_text(json.dumps(record))


class DecisionTracesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        root = Path(tmp.name)
        cls.data, cls.archive, cls.p1, cls.p15 = (root / name for name in ("data", "run", "graphs", "revisions"))
        failures = dict(read_peer=2, answer=2)

        def original(request):
            result = with_change(request)
            name = result["choices"][0]["message"]["tool_calls"][0]["function"]["name"]
            ctx = json.loads(request["messages"][-1]["content"])
            if failures.get(name) and (name == "read_peer" or ctx.get("belief_revision", {}).get("statement")):
                failures[name] -= 1
                return response(name, unexpected="discarded draft")
            return result

        def fixed(request):
            ctx = json.loads(request["messages"][-1]["content"])
            if not ctx["belief_revision"]["statement"]:
                return submit(request)
            # Reject both P1 modes on the first topic, even if P1.5 later succeeds.
            if ctx["question"] == first_topic:
                return response("answer", unexpected="discarded control")
            return with_change(request)

        with redirect_stdout(StringIO()), redirect_stderr(StringIO()), provider() as calls, \
                patch.object(ablation, "corpus_path", local_books), patch.object(graphs, "corpus_path", local_books):
            dataset.run(cls.data)
            calls.side_effect = original
            ablation.run(cls.data, cls.archive, live=True, suite="debates")
            first_topic = json.loads((cls.archive / "manifest.json").read_text())["openings"][0]["question"]
            calls.side_effect = fixed
            graphs.run(cls.data, cls.p1, run_dir=cls.archive, live=True)
            calls.side_effect = submit
            revisions.run(cls.data, cls.archive, cls.p1, cls.p15, live=True)

    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.out = self.root / "traces"
        self.enterContext(patch.object(ModelClient, "configure", side_effect=AssertionError))
        self.enterContext(patch.object(graphs, "corpus_path", local_books))
        self.options = dict(dataset=self.data, graph_dir=self.p1, revision_dir=self.p15)

    def test_original_decisions_include_failed_and_withheld_turns_without_future_information(self):
        report = traces.run(self.archive, self.out)
        self.assertEqual(report["outcomes"], dict(failed=2, withheld=2, committed=64))
        self.assertEqual(report["failures_by_stage"], dict(peer_understanding=1, answer=1))
        self.assertEqual(report["complete_decisions"], 67)
        _, rows, attempts, blind = traces.load_dataset(self.out)
        self.assertEqual(attempts, [])
        self.assertEqual(blind, [])
        for row in rows:
            self.assertEqual(len(row["history"]), (row["round_id"] - 1) * 2)
            self.assertTrue(all(m["round_id"] < row["round_id"] for m in row["history"]))
            self.assertEqual(row["beliefs_after"] is not None, row["status"] == "committed")
            self.assertEqual(row["answer"] is not None, row["status"] != "failed")
            self.assertTrue(all(b["source_message"].endswith(row["speaker"]) for b in row["beliefs_before"]))
            if row["failure_stage"] == "peer_understanding":
                self.assertEqual(row["eligible_target_ids"], row["inbox_ids"])
                self.assertFalse(row["stages"]["peer_understanding"]["valid"])
                for field in ("focus", "reading", "revision", "decision"):
                    self.assertIsNone(row[field])
            else:
                self.assertIn(row["focus"]["message_id"], row["inbox_ids"])
                self.assertEqual(row["revision"]["trigger_ref"], row["focus"]["ref_id"])
        self.assertNotIn("discarded draft", str(rows))

    def test_belief_audit_uses_original_turns_and_ignores_all_fixed_attempts(self):
        traces.run(self.archive, self.out, **self.options)
        with patch.object(ModelClient, "complete", side_effect=AssertionError):
            summary = beliefs.run(self.out, ModelClient("deepseek", "fixture", ""))
        self.assertEqual(summary["unavailable"], {"peer_understanding": 1})
        self.assertEqual(summary["committed"]["snapshots"], 64)
        self.assertEqual(summary["decisions"]["eligible"], 67)
        self.assertEqual(summary["answers"]["eligible"], 66)
        self.assertEqual(summary["alignment_by_outcome"]["withheld"]["eligible"], 2)
        self.assertEqual(summary["planned_samples"], 8 + 67 + 66)

    def test_acts_include_unpublished_decisions_and_replay_committed_history_only(self):
        traces.run(self.archive, self.out, **self.options)
        report = acts.run(self.out, ModelClient("deepseek", "fixture", ""))
        self.assertEqual(report["unavailable"], {"peer_understanding": 1})
        self.assertEqual(report["planned_samples"], 8 + 67)
        self.assertEqual({key: value["eligible"] for key, value in report["by_outcome"].items()},
                         dict(failed=1, withheld=2, committed=64))
        _, rows, _, _ = traces.load_dataset(self.out)
        later = next(r for r in rows if r["round_id"] == 3)
        later["history"][-1]["argument"]["nodes"][0]["text"] = "Different prior publication."
        with self.assertRaisesRegex(ValueError, "committed prefix"):
            list(acts._choices(rows))

    def test_cli_pairs_every_task_once_and_keeps_grading_inputs_blind(self):
        with redirect_stdout(StringIO()) as stdout:
            main(["evaluate", "dialogue-traces", "--run", str(self.archive), "--dataset", str(self.data),
                  "--graphs", str(self.p1), "--revisions", str(self.p15), "--output", str(self.out)])
        report = json.loads(stdout.getvalue())
        self.assertEqual(report, traces.run(self.archive, **self.options))
        self.assertTrue(report["semantic_grades_pending"])
        self.assertEqual(report["by_source"]["synthetic"]["tasks"], 9)
        self.assertEqual(report["by_source"]["archive"]["tasks"], 67)
        self.assertEqual(report["strict_vs_separate"], {"only_separate": 5, "both": 12})
        self.assertEqual(report["by_source"]["synthetic"]["strict_vs_relaxed"], {"both": 9})
        _, rows, attempts, blind = traces.load_dataset(self.out)
        self.assertEqual(len(attempts), 2 * (67 + 9) + 17)
        self.assertEqual(len(blind), report["fixed"]["candidates"])
        self.assertEqual(len(blind), len({v["id"] for v in blind}))
        self.assertIn(PRIVATE, str(rows))
        for hidden in (PRIVATE, "Only the supplied passage", "discarded control", "unknown_refs",
                       "belief_id", "context_digest", "target_selection", "deepseek", "S01-", "D01-"):
            self.assertNotIn(hidden, str(blind))
        views = {v["id"]: v for v in blind}
        for a in attempts:
            if not a["valid"]:
                self.assertIsNone(a["sample_id"])
                continue
            view = views[a["sample_id"]]
            self.assertEqual(set(view), {"id", "speaker", "question", "history", "target", "act",
                                         "passages", "response", "public_statement"})
            self.assertEqual(view["target"], dict(message_id=a["target"], ref_id=a["focus"]))
            self.assertEqual(list(view["passages"]), a["passages"])
            if a["revision"] == "narrow":
                self.assertEqual(view["public_statement"], STATEMENT)
            if a["evidence"] == "none":
                self.assertEqual(set(view["response"]), {"point", "response", "justification", "questions"})
        with self.assertRaises(FileExistsError):
            traces.run(self.archive, self.out)
        path = self.out / "blind.jsonl"
        path.write_text(path.read_text().replace(STATEMENT, "A different position."))
        with self.assertRaisesRegex(ValueError, "Changed decision trace"):
            traces.load_dataset(self.out)

    def test_partial_stage_mismatch_is_rejected_before_export(self):
        altered = self.root / "archive"
        shutil.copytree(self.archive, altered)
        record = next(p for p in (altered / "records").glob("D*-?-?.json")
                      if json.loads(p.read_text())["result"][2]["result"]["reading"] is None)
        rewrite_record(record, lambda rows: rows[2]["result"]["metrics"]["peer_understanding"].update(valid=True))
        with self.assertRaisesRegex(ValueError, "does not match its stage"):
            traces.run(altered, self.out)
        self.assertFalse(self.out.exists())

    def test_mismatched_fixed_inputs_and_cross_arm_replacements_fail_closed(self):
        with self.assertRaisesRegex(ValueError, "--dataset"):
            traces.run(self.archive, self.out, revision_dir=self.p15)
        altered = self.root / "graphs"
        shutil.copytree(self.p1, altered)
        record = next((altered / "records").glob("S*-relaxed.json"))
        rewrite_record(record, lambda result: result.update(context_digest="wrong"))
        with self.assertRaisesRegex(ValueError, "Inconsistent fixed"):
            traces.run(self.archive, self.out, dataset=self.data, graph_dir=altered)
        path = altered / "manifest.json"
        path.write_text(json.dumps(dict(json.loads(path.read_text()), model="changed")))
        with self.assertRaisesRegex(ValueError, "Fixed task schedule"):
            traces.run(self.archive, self.out, dataset=self.data, graph_dir=altered)
        self.assertFalse(self.out.exists())

    def test_missing_or_retargeted_separate_answer_cannot_enter_blind_grading(self):
        altered = self.root / "revisions"
        shutil.copytree(self.p15, altered)
        record = next((altered / "records").glob("*-separate.json"))
        rewrite_record(record, lambda result: result["answer"].update(target_refs=["p99"]))
        self.options["revision_dir"] = altered
        with self.assertRaisesRegex(ValueError, "selected peer reading focus"):
            traces.run(self.archive, self.out, **self.options)
        record.unlink()
        with self.assertRaises(FileNotFoundError):
            traces.run(self.archive, self.out, **self.options)
        self.assertFalse(self.out.exists())
