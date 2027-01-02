"""Offline checks for reading isolation, semantic controls and bounded paid grading."""

import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from dataclasses import asdict
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from symposion.cli import main
from symposion.evaluation.dialogue import traces, understanding
from symposion.evaluation.dialogue.reading_rubric import VIEW, from_trace
from symposion.evaluation.dialogue.scenarios import fixed_scenarios
from symposion.evaluation.shared.reports import write_json
from symposion.mas.deliberation.understanding import PeerReading
from symposion.models.client import ModelClient
from tests.fixtures.responses import evidence_scores as scores


def example():
    case = next(c for c in fixed_scenarios() if c.id == "S04")
    peer = case.messages[1]
    reading = PeerReading(case.reader, peer.sender_id, peer.id, "q1", "The limit requires pain relief.",
                          "Is fortitude relief or endurance?", "", "")
    history = [asdict(m) for m in case.messages]
    return dict(id="historical", speaker=case.reader, round_id=3, question=case.question,
                status="withheld", failure_stage=None, stages={VIEW: dict(valid=True)},
                history=history, inbox_ids=[peer.id, case.messages[-1].id], eligible_target_ids=[peer.id],
                reading=asdict(reading), focus=asdict(case.focus), policy="hidden-policy",
                revision="hidden-proposal", answer="hidden-answer", decision="hidden-act")


def reply(request):
    data = scores(request)
    data["scope"]["score"] = None
    return dict(choices=[dict(message=dict(content=json.dumps(data)), finish_reason="stop")],
                usage=dict(prompt_tokens=10, completion_tokens=4))


class PeerUnderstandingTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.out = self.root / "judge"
        self.enterContext(redirect_stderr(StringIO()))
        self.client = ModelClient("deepseek", "deepseek-v4-pro", "")
        question = example()
        inference = deepcopy(question)
        inference.update(id="other", status="failed", failure_stage="answer")
        inference["reading"]["focus_ref"] = inference["focus"]["ref_id"] = "i1"
        missing = dict(question, id="missing", status="failed", failure_stage=VIEW,
                       stages={VIEW: dict(valid=False)}, reading=None, focus=None)
        table = [question, inference, missing]
        manifest = traces._manifest({"archive": "test"}, table, [], [])
        (self.root / "private").mkdir()
        for path, rows in zip(traces.TABLES, (table, [], []), strict=True):
            (self.root / path).write_text("".join(json.dumps(row) + "\n" for row in rows))
        write_json(self.root / "manifest.json", manifest)

    def run_judge(self, **kwargs):
        return understanding.run(self.root, self.client, self.out, **kwargs)

    def test_preview_targets_earlier_message_and_omits_later_private_information(self):
        with patch.object(ModelClient, "complete", side_effect=AssertionError), redirect_stdout(StringIO()) as text:
            main(["evaluate", "dialogue-understanding", "--traces", str(self.root)])
        report = json.loads(text.getvalue())
        self.assertEqual((report["opportunities"], report["eligible"], report["pending"]), (3, 2, 2))
        self.assertEqual(report["unavailable"], {VIEW: 1})
        self.assertEqual((report["planned_samples"], report["max_new_calls"]), (8, 16))
        _, jobs, index = understanding.schedule(self.root)
        rubric, request = jobs[VIEW, index["historical"]["sample_id"]]
        payload = json.loads(request["messages"][1]["content"])
        self.assertEqual(set(payload), {"question", "sender_id", "reader_id", "argument", "focus_ref", "reading"})
        self.assertEqual(payload["focus_ref"], "q1")
        self.assertEqual(payload["argument"], json.loads(json.dumps(example()["history"][1]["argument"])))
        self.assertIn("question_intent", rubric.criteria)
        for hidden in ("hidden-", "historical", "withheld", "deepseek", "expected", "sample_id"):
            self.assertNotIn(hidden, json.dumps(payload))
        self.assertEqual(len(jobs), 8)

    def test_controls_are_matched_and_expectations_stay_local(self):
        _, jobs, index = understanding.schedule(self.root)
        for case in ("scope", "attribution", "question"):
            positive, negative = (index[case + "-" + v] for v in ("faithful", "distorted"))
            self.assertEqual(set(positive["expected"].values()), {2})
            self.assertEqual(set(negative["expected"].values()), {0})
            a, b = [json.loads(jobs[VIEW, link["sample_id"]][1]["messages"][1]["content"])
                    for link in (positive, negative)]
            self.assertNotEqual(a["reading"].pop("reason"), b["reading"].pop("reason"))
            self.assertEqual(a, b)

    def test_wrong_recipient_focus_and_later_message_are_rejected(self):
        for mutation in ("recipient", "sender", "focus", "round", "inbox"):
            row = example()
            if mutation == "recipient":
                row["history"][1]["argument"]["nodes"][-1]["addressed_to"] = "user"
            if mutation == "sender":
                row["reading"]["sender_id"] = row["speaker"]
            if mutation == "focus":
                row["focus"]["ref_id"] = "p1"
            if mutation == "round":
                row["round_id"] = 1
            if mutation == "inbox":
                row["inbox_ids"] = []
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                from_trace("test", row)

    def test_distinct_nonempty_fields_and_exact_focus_are_required(self):
        _, (rubric, request) = from_trace("test", example())
        grade = scores(request)
        rubric.validate_response(grade)
        for key, slot, value in (("focus", "compare_to", "peer.i1"),
                                 ("attribution", "reading", "reading.uncertainty"),
                                 ("question_intent", "reading", "reading.thesis"),
                                 ("consistency", "compare_to", "reading.reason")):
            bad = deepcopy(grade)
            bad[key]["evidence_refs"][slot] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                rubric.validate_response(bad)
        grade["scope"]["score"] = True
        with self.assertRaises(ValueError):
            rubric.validate_response(grade)

    def test_resume_counts_all_outcomes_without_mixing_controls_or_unknowns(self):
        with patch.object(ModelClient, "complete", side_effect=reply) as calls:
            initial = self.run_judge(live=True, limit=6, workers=2)
            self.assertEqual(initial["graded"], 0)
            self.assertEqual(initial["calibration"]["graded"], 6)
            self.assertEqual(initial["calibration"]["matched"], 2)
            report = self.run_judge(live=True, resume=True)
            self.assertEqual(report["graded"], 2)
            self.assertEqual(report["dimensions"]["scope"]["unknown"], 2)
            self.assertIsNone(report["dimensions"]["scope"]["mean"])
            self.assertEqual(report["dimensions"]["question_intent"]["na"], 1)
            self.assertEqual(report["dimensions"]["question_intent"]["scored"], 1)
            self.assertEqual(report["full_marks"], 0)
            self.assertEqual(report["by_outcome"], {"failed": {"graded": 1, "full_marks": 0},
                                                     "withheld": {"graded": 1, "full_marks": 0}})
            self.assertEqual(self.run_judge(resume=True)["max_new_calls"], 0)
            self.assertEqual(self.run_judge(live=True, resume=True), report)
            self.assertEqual(calls.call_count, 8)

    def test_full_marks_exclude_controls_and_respect_applicable_dimensions(self):
        def respond(request):
            data = scores(request)
            if "question_intent" in data:
                data["question_intent"]["score"] = 1
            return dict(choices=[dict(message=dict(content=json.dumps(data)), finish_reason="stop")])

        with patch.object(ModelClient, "complete", side_effect=respond):
            report = self.run_judge(live=True)
        self.assertEqual((report["graded"], report["full_marks"]), (2, 1))
        self.assertEqual(report["by_outcome"]["failed"]["full_marks"], 1)
        self.assertEqual(report["by_outcome"]["withheld"]["full_marks"], 0)

    def test_one_repair_including_after_interruption_and_no_charge_for_tampered_resume(self):
        bad = dict(choices=[dict(message=dict(content="{}"), finish_reason="stop")])
        with patch.object(ModelClient, "complete", side_effect=[bad, KeyboardInterrupt]):
            with self.assertRaises(KeyboardInterrupt):
                self.run_judge(live=True, limit=1)
        self.assertEqual(self.run_judge(resume=True, limit=1)["max_new_calls"], 1)
        with patch.object(ModelClient, "complete", return_value=bad) as calls:
            report = self.run_judge(live=True, resume=True)
            self.assertEqual(report["judge_failed"], 2)
            self.assertEqual(report["repairs"], 8)
            self.assertEqual(report["judge_usage"]["llm_calls"], 16)
            self.assertEqual(self.run_judge(live=True, resume=True), report)
            self.assertEqual(calls.call_count, 15)
            path = self.out / "results.json"
            rows = json.loads(path.read_text())
            write_json(path, rows + rows[-1:])
            with self.assertRaisesRegex(ValueError, "attempt history"):
                self.run_judge(live=True, resume=True)
            self.assertEqual(calls.call_count, 15)

    def test_transport_failure_stops_and_is_not_retried(self):
        with patch.object(ModelClient, "complete", side_effect=OSError("private error")) as calls:
            with self.assertRaisesRegex(ValueError, "request failed"):
                self.run_judge(live=True)
            self.assertEqual(calls.call_count, 1)
        self.assertNotIn("private error", (self.out / "results.json").read_text())
        self.assertEqual(self.run_judge(resume=True)["planned_samples"], 7)
        with patch.object(ModelClient, "complete", side_effect=AssertionError):
            write_json(self.out / "index.json", {})
        with self.assertRaisesRegex(ValueError, "Changed evaluation index"):
                self.run_judge(live=True, resume=True)
