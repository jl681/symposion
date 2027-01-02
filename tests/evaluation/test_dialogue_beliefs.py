"""Offline regression checks for independent belief decisions, answers and committed state."""

import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from symposion.cli import main
from symposion.evaluation.dialogue import beliefs, traces
from symposion.evaluation.dialogue.belief_audit import replay
from symposion.evaluation.dialogue.belief_rubric import ANSWER, DECISION
from symposion.evaluation.shared.reports import write_json
from symposion.mas.deliberation.beliefs import Operation
from symposion.models.client import ModelClient
from tests.fixtures.dialogue import pair
from tests.fixtures.responses import evidence_scores as scores


def simulated_grade(request):
    data = scores(request)
    if "operation" in data:
        data["operation"]["score"] = "clarify" if "proposal.statement" in str(data) else None
    return dict(choices=[dict(message=dict(content=json.dumps(data)), finish_reason="stop")])


class BeliefEvaluationTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(redirect_stderr(StringIO()))
        self.source, self.output = root / "traces", root / "results"
        self.client = ModelClient("deepseek", "fixture", "")
        (self.source / "private").mkdir(parents=True)
        rows = pair()
        for path, items in zip(traces.TABLES, (rows, [], []), strict=True):
            (self.source / path).write_text("".join(json.dumps(row) + "\n" for row in items))
        write_json(self.source / "manifest.json", traces._manifest({"archive": "test"}, rows, [], []))
        _, self.jobs, self.index = beliefs.schedule(self.source)

    def run_judge(self, **kwargs):
        return beliefs.run(self.source, self.client, self.output, **kwargs)

    def test_cli_preview_and_independent_views(self):
        with patch.object(ModelClient, "complete", side_effect=AssertionError), redirect_stdout(StringIO()) as out:
            main(["evaluate", "dialogue-beliefs", "--traces", str(self.source)])
        preview = json.loads(out.getvalue())
        self.assertEqual((preview["planned_samples"], preview["max_new_calls"]), (12, 24))
        self.assertEqual(preview["committed"], {"snapshots": 2, "changes": 1})
        self.assertEqual(preview["proposed_changes_by_outcome"], {"committed": 1})
        link = self.index["traces"]["test-epictetus"]
        decision = self.jobs[DECISION, link["decision_id"]][1]["messages"][1]["content"]
        answer = self.jobs[ANSWER, link["answer_id"]][1]["messages"][1]["content"]
        self.assertIn("Private basis.", decision)
        self.assertNotIn("Private basis.", answer)
        self.assertNotIn("Later reasoning.", decision)
        self.assertIn("Later reasoning.", answer)
        self.assertNotIn("Opening reason.", answer)
        for hidden in ("test-epictetus", "Private reading", "Private goal.", "committed", "narrow",
                       "beliefs_after", "expected", "operation", "sample_id"):
            self.assertNotIn(hidden, decision + answer)

    def test_controls_are_matched_and_answers_hide_the_proposal_reason(self):
        controls = self.index["controls"]
        self.assertEqual(len(controls), 8)
        for first, second, field in (("retention", "concealed-limit", "reason"),
                                     ("existing-limit", "new-limit", "statement"),
                                     ("relevant-reason", "unrelated-reason", "reason"),
                                     ("consistent-answer", "silent-change", "answer")):
            inputs = []
            for name in (first, second):
                link = controls[name]
                raw = self.jobs[link["view"], link["sample_id"]][1]["messages"][1]["content"]
                self.assertNotIn(name, raw)
                inputs.append(json.loads(raw))
            if field == "answer":
                self.assertNotIn("reason", inputs[0]["proposal"])
                self.assertNotEqual(*(i["answer"]["nodes"][0].pop("text") for i in inputs))
            else:
                self.assertNotEqual(*(i["proposal"].pop(field) for i in inputs))
            self.assertEqual(*inputs)

    def test_replay_binds_the_prior_focus_statement_and_commit(self):
        rows = pair()
        for field, key, value in (("revision", "trigger_ref", "i1"), ("revision", "belief_id", "1-epicurus/t1"),
                                  ("revision", "statement", "Not in answer."), ("answer", "target_refs", ["i1"])):
            data = deepcopy(rows)
            data[0][field][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                list(replay(data))
        for snapshot in ("beliefs_before", "beliefs_after"):
            data = deepcopy(rows)
            data[0][snapshot][0]["claim"] = "Stale."
            with self.assertRaises(ValueError):
                list(replay(data))
        rows[0]["committed"] = False
        with self.assertRaisesRegex(ValueError, "round commit"):
            list(replay(rows))

    def test_all_operations_replay_and_withheld_answers_never_update_state(self):
        for op in Operation:
            rows = pair(op)
            self.assertEqual(list(replay(rows))[0][1].operation, op)
            self.assertEqual(rows[0]["beliefs_after"][0]["active"], op != Operation.RETRACT)
        for row in rows:
            row.update(committed=False, status="withheld", beliefs_after=None)
        rows[1].update(answer=None, failure_stage="answer", status="failed")
        self.assertIsNotNone(list(replay(rows))[0][-1])
        rows[0]["beliefs_after"] = rows[0]["beliefs_before"]
        with self.assertRaisesRegex(ValueError, "commit status"):
            list(replay(rows))

    def test_operation_is_categorical_and_focus_evidence_must_match(self):
        link = self.index["traces"]["test-epictetus"]
        rubric, request = self.jobs[DECISION, link["decision_id"]]
        grade = scores(request)
        for invalid in (True, 2, "widen"):
            grade["operation"]["score"] = invalid
            with self.assertRaises(ValueError):
                rubric.validate_response(grade)
        grade["operation"]["score"] = "clarify"
        valid = rubric.validate_response(grade)
        self.assertEqual(valid["grades"]["operation"]["score"], "clarify")
        grade["relevance"]["evidence_refs"]["peer"] = "peer.i1"
        with self.assertRaises(ValueError):
            rubric.validate_response(grade)
        valid["grades"]["justification"]["evidence_refs"].reverse()
        with self.assertRaises(ValueError):
            rubric.validate(valid["grades"])

    def test_resume_preserves_mismatches_unknowns_and_separate_denominators(self):
        with patch.object(ModelClient, "complete", side_effect=simulated_grade) as calls:
            initial = self.run_judge(live=True, limit=8, workers=2)
            self.assertEqual(initial["calibration"]["graded"], 8)
            self.assertEqual(initial["decisions"]["graded"], 0)
            pending = self.run_judge(resume=True)
            self.assertEqual((pending["planned_samples"], pending["max_new_calls"]), (4, 8))
            report = self.run_judge(live=True, resume=True)
            self.assertEqual(report["decisions"]["operations"],
                             dict(classified=1, unknown=1, matched=0, by_declared={"retain": {}, "narrow": {"clarify": 1}}))
            self.assertEqual(report["answers"]["graded"], 2)
            self.assertEqual(report["decisions_by_outcome"]["committed"], report["decisions"])
            self.assertEqual(report["alignment_by_outcome"]["withheld"]["eligible"], 0)
            self.assertEqual(report, self.run_judge(live=True, resume=True))
            self.assertEqual(calls.call_count, 12)
            self.index["traces"]["test-epictetus"]["operation"] = "clarify"
            write_json(self.output / "index.json", self.index)
            with self.assertRaisesRegex(ValueError, "Changed evaluation index"):
                self.run_judge(live=True, resume=True)
            self.assertEqual(calls.call_count, 12)
