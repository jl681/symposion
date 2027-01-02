"""Offline checks for the boundary between a speaker's plan and later execution."""

import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from dataclasses import replace
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from symposion.cli import main
from symposion.evaluation.dialogue import acts, traces
from symposion.evaluation.dialogue.act_controls import controls
from symposion.evaluation.dialogue.act_rubric import VIEW, build_job
from symposion.evaluation.shared.reports import write_json
from symposion.mas.deliberation.acts import DialogueAct
from symposion.models.client import ModelClient
from tests.fixtures.dialogue import pair
from tests.fixtures.responses import evidence_scores


class DialogueActEvaluationTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(redirect_stderr(StringIO()))
        self.source, self.output = root / "traces", root / "judge"
        self.client = ModelClient("deepseek", "fixture", "")
        (self.source / "private").mkdir(parents=True)
        rows = pair()
        for row in rows:
            row.update(committed=False, status="withheld", beliefs_after=None, policy="hidden-policy")
        rows[1].update(answer=None, status="failed", failure_stage="answer")
        for path, items in zip(traces.TABLES, (rows, [], []), strict=True):
            (self.source / path).write_text("".join(json.dumps(item) + "\n" for item in items))
        write_json(self.source / "manifest.json", traces._manifest({"archive": "test"}, rows, [], []))
        _, self.jobs, self.index = acts.schedule(self.source)

    def job(self, name):
        return self.jobs[VIEW, self.index[name]["sample_id"]]

    def payload(self, name):
        return json.loads(self.job(name)[1]["messages"][1]["content"])

    def test_preview_checks_both_actors_without_exposing_outcomes_or_other_private_steps(self):
        with patch.object(ModelClient, "complete", side_effect=AssertionError), redirect_stdout(StringIO()) as out:
            main(["evaluate", "dialogue-acts", "--traces", str(self.source)])
        report = json.loads(out.getvalue())
        self.assertEqual((report["planned_samples"], report["max_new_calls"]), (10, 20))
        self.assertEqual(report["act_counts"], dict(distinguish=2))
        for name in ("test-epictetus", "test-epicurus"):
            payload = self.payload(name)
            self.assertEqual(set(payload), {"question", "speaker", "history", "focus", "allowed_acts",
                                            "decision", "position"})
            self.assertEqual(payload["decision"]["reason"], "Private act reason.")
            self.assertEqual(payload["decision"]["goal"], "Private goal.")
            self.assertTrue(all(m["round_id"] == 1 for m in payload["history"]))
            for hidden in (name, "Later reasoning.", "Private basis.", "Private reading", "hidden-policy",
                           "withheld", "failed", "sample_id", "expected", "beliefs_after"):
                self.assertNotIn(hidden, json.dumps(payload))
        self.assertIn("revise", self.payload("test-epictetus")["allowed_acts"])
        self.assertNotIn("revise", self.payload("test-epicurus")["allowed_acts"])

    def test_unavailable_or_invalid_stage_and_illegal_choices(self):
        for mutation in ("stage", "reason", "goal", "inbox", "accept", "revise", "question"):
            rows = pair()
            row = rows[1]
            if mutation == "stage":
                row["stages"][VIEW]["valid"] = False
            elif mutation in ("reason", "goal"):
                row["decision"][mutation] = " "
            elif mutation == "inbox":
                row["inbox_ids"] = []
            else:
                row["decision"]["act"] = dict(accept="accept_answer", revise="revise",
                                               question="answer_question")[mutation]
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                for _, args in acts._choices(rows):
                    build_job("check", *args)

    def test_controls_change_one_issue_and_keep_labels_local(self):
        self.assertEqual(sum("expected" in link for link in self.index.values()), 8)
        for positive, negative, field in (("ambiguous", "explicit", "history"),
                                          ("new-detail", "repeated", "goal"),
                                          ("settled", "premature", "history"),
                                          ("challenge", "contrary-act", "act")):
            a, b = self.payload(positive), self.payload(negative)
            self.assertNotIn("expected", a)
            if field == "history":
                self.assertNotEqual(a.pop(field), b.pop(field))
            else:
                self.assertNotEqual(a["decision"].pop(field), b["decision"].pop(field))
            self.assertEqual(a, b)
        progress = self.payload("repeated")["question_progress"]
        self.assertEqual(progress["clarifications"][0]["status"], "answered")
        self.assertEqual(progress["resolution"], "open")
        self.assertEqual(self.payload("settled")["original_question"],
                         dict(message_id="1-epicurus", ref_id="q1"))

    def test_only_eligible_peer_questions_and_their_legal_acts(self):
        _, args, _ = next(controls())
        question, access, actor, focus, revision, decision = args
        for bad in (DialogueAct.OBJECT, DialogueAct.ACCEPT_ANSWER):
            with self.assertRaises(ValueError):
                build_job("case", *args[:-1], replace(decision, act=bad))
        other = replace(focus, message_id=access.completed[0].id)
        with self.assertRaises(ValueError):
            build_job("case", question, access, actor, other,
                      replace(revision, trigger_message=other.message_id), decision)

    def test_evidence_is_message_local_and_conditional_dimensions_are_enforced(self):
        for name, field, slot, invalid in (
            ("challenge", "appropriateness", "focus", "1-epictetus.i1"),
            ("settled", "appropriateness", "original", "2-epicurus.q1"),
            ("repeated", "follow_up", "earlier", "1-epictetus.q1"),
            ("test-epictetus", "position", "position", "position.prior"),
            ("test-epicurus", "justification", "decision", "decision.goal"),
        ):
            rubric, request = self.job(name)
            data = evidence_scores(request)
            rubric.validate_response(data)
            data[field]["evidence_refs"][slot] = invalid
            with self.subTest(name=name), self.assertRaises(ValueError):
                rubric.validate_response(data)
        self.assertEqual(set(self.job("challenge")[0].fixed_scores), {"follow_up", "ambiguity"})
        self.assertEqual(set(self.job("ambiguous")[0].fixed_scores), {"follow_up"})
        self.assertEqual(self.job("repeated")[0].fixed_scores, {})

    def test_one_correction_and_offline_resume_separate_controls_unknowns_and_missing_grades(self):
        def respond(request):
            data = evidence_scores(request)
            data["justification"]["score"] = None
            payload = json.loads(request["messages"][1]["content"])
            if payload["decision"]["reason"] == "Private act reason." and payload["speaker"] == "epicurus":
                data["goal"]["score"] = 4
            return dict(choices=[dict(message=dict(content=json.dumps(data)), finish_reason="stop")])

        def run(**options):
            return acts.run(self.source, self.client, self.output, **options)

        with patch.object(ModelClient, "complete", side_effect=respond) as calls:
            first = run(live=True, limit=8)
            self.assertEqual((first["calibration"]["graded"], first["graded"]), (8, 0))
            self.assertEqual(run(resume=True)["max_new_calls"], 4)
            final = run(live=True, resume=True)
            self.assertEqual((final["repairs"], final["judge_failed"], final["pending"]), (1, 1, 0))
            self.assertEqual(final["dimensions"]["justification"]["unknown"], 1)
            self.assertEqual(final["dimensions"]["ambiguity"]["na"], 1)
            self.assertEqual(final["by_outcome"]["withheld"]["graded"], 1)
            self.assertEqual(final["by_outcome"]["failed"]["judge_failed"], 1)
            self.assertEqual(run(live=True, resume=True), final)
            self.assertEqual(calls.call_count, 11)
            records = json.loads((self.output / "results.json").read_text())
            extra = deepcopy(records[-1])
            write_json(self.output / "results.json", records + [extra])
            with self.assertRaisesRegex(ValueError, "attempt history"):
                run(live=True, resume=True)
            self.assertEqual(calls.call_count, 11)
