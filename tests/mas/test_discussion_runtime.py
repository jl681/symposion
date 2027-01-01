"""Exercise answer acceptance through the normal turn, checkpoint and replay paths."""

import json
from contextlib import closing, redirect_stdout, redirect_stderr
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from symposion.cli import main
from symposion.evaluation.memory.ablation import load_run, manifest, run
from symposion.evaluation.memory.prefix import freeze
from symposion.evaluation.memory.rubric import build_job
from symposion.evaluation.termination import load_rounds
from symposion.mas.memory.context_budget import ContextBudget
from symposion.mas.persistence.restoration import discussion_snapshot
from symposion.mas.persistence.storage import DebateStore
from symposion.models.client import ModelClient
from symposion.paths import PACKAGE
from tests.fixtures.model import provider
from tests.fixtures.questions import review_answer


class DiscussionRuntimeTests(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "review.jsonl"
        self.store = DebateStore(self.path.with_suffix(".db"), "local")
        fixture = provider()
        self.calls = fixture.__enter__()
        self.addCleanup(fixture.__exit__, None, None, None)
        self.calls.side_effect = review_answer

    def run_cli(self, *options):
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            main(["debate", "--live", "--session-db", str(self.store.path), *options])

    def state(self, n):
        debate = self.store.load("review")
        with closing(self.store._connect()) as db:
            return discussion_snapshot(db, debate, "epictetus", n)

    def test_acceptance_survives_window_resume_and_frozen_evaluation(self):
        self.run_cli("--session", "review", "--memory", "window", "--transcript", str(self.path))
        rows = [json.loads(line) for line in self.path.read_text().splitlines()]
        self.assertEqual([row["message"]["act"] for row in rows[-2:]], ["accept_answer", "object"])
        self.assertEqual(self.calls.call_count, sum(r["result"]["metrics"]["llm_calls"] for r in rows))
        for call in self.calls.call_args_list:
            request = call.args[0]
            data = json.loads(request["messages"][-1]["content"])
            fn = request["tools"][0]["function"]
            if fn["name"] == "select_act":
                if data["peer_act"] is None:
                    self.assertEqual(data["question_progress"]["status"], "unanswered")
                    self.assertNotIn("accept_answer", fn["parameters"]["properties"]["act"]["enum"])
                else:
                    self.assertIn("accept_answer", fn["parameters"]["properties"]["act"]["enum"])
                    self.assertEqual(data["your_original_question"]["text"], "Which premise needs support?")
            if data.get("dialogue_decision", {}).get("act") == "accept_answer":
                self.assertEqual(data["your_original_question"], "Which premise needs support?")
                self.assertEqual([m["id"] for m in data["inbox"]], ["2-epicurus"])
                self.assertEqual(sum(m["role"] == "assistant" for m in request["messages"]), 1)

        self.calls.reset_mock()
        self.assertTrue(all(q.resolution == "open" for q in self.state(2).questions))
        state = self.state(3)
        self.assertEqual([q.resolution for q in state.questions if q.round_id == 1 and q.ref.ref_id == "q1"],
                         ["resolved", "disputed"])
        self.assertEqual(state.disagreements[0].objection_ids, ("3-epicurus",))
        other = self.path.with_name("export.jsonl")
        self.run_cli("--resume", "review", "--transcript", str(other))
        self.assertEqual(other.read_bytes(), self.path.read_bytes())
        self.assertEqual(len(load_rounds(other)[2]), 3)
        cases = freeze(other, 3, ContextBudget(1, 2048), PACKAGE / "data")
        preview = manifest(cases, ModelClient("deepseek", "fixture", ""), 1)
        self.assertEqual(preview["policy"], "act-or-last-cited-turn-v2")
        self.assertEqual(len(preview["schedule"]), 6)
        prefix = json.loads(json.dumps(cases[0].snapshot()))
        answer = rows[-2]["result"]["answer"]
        rubric, job = build_job(prefix, answer, "review")
        data = json.loads(job["messages"][-1]["content"])
        self.assertEqual(data["task"]["original_question"], "own1.q1")
        self.assertEqual(data["evidence"], [])
        self.assertNotIn("groundedness", rubric.criteria)
        self.assertIsNone(rubric.fixed_scores["groundedness"]["score"])
        other_prefix = json.loads(json.dumps(cases[1].snapshot()))
        cited, _ = build_job(other_prefix, rows[-1]["result"]["answer"], "objection")
        self.assertIn("groundedness", cited.criteria)
        prefix["context"]["accepted_question"] = "Wrong question?"
        with self.assertRaisesRegex(ValueError, "original question"):
            build_job(prefix, answer, "review")
        self.calls.assert_not_called()

    def test_progress_replay_rejects_a_silent_change_in_evidence_policy(self):
        self.run_cli("--session", "review", "--transcript", str(self.path))
        rows = [json.loads(line) for line in self.path.read_text().splitlines()]
        rows[-1].pop("act_responses")
        self.path.write_text("\n".join(map(json.dumps, rows)))
        with self.assertRaisesRegex(ValueError, "response evidence policy"):
            load_rounds(self.path)
        for row in rows:
            row.pop("act_responses", None)
        self.path.write_text("\n".join(map(json.dumps, rows)))
        with self.assertRaisesRegex(ValueError, "response evidence policy"):
            load_rounds(self.path)

    def test_frozen_mixed_round_matches_preview_and_preserves_evidence_by_act(self):
        self.run_cli("--session", "review", "--transcript", str(self.path))
        cases = freeze(self.path, 3, ContextBudget(1, 2048), PACKAGE / "data")
        output = self.path.with_name("mixed")
        self.calls.reset_mock()
        with redirect_stderr(StringIO()):
            run(cases, ModelClient("deepseek", "fixture", ""), output, live=True)
        self.assertEqual(self.calls.call_count, 6)
        manifest_data, trials = load_run(output)
        self.assertEqual(len(trials), 6)
        for trial in trials.values():
            self.assertIsNone(trial["error"])
            prefix = manifest_data["blocks"][trial["block"]]["prefix"]
            rubric, _ = build_job(prefix, trial["answer"], "review")
            cited = prefix["decision"]["act"] == "object"
            self.assertEqual(bool(trial["answer"]["citations"]), cited)
            self.assertEqual("groundedness" in rubric.criteria, cited)

    def test_failed_partner_cannot_publish_a_private_acceptance(self):
        def fail(request):
            data = json.loads(request["messages"][-1]["content"])
            if data.get("dialogue_decision", {}).get("act") == "object":
                raise OSError("offline")
            return review_answer(request)

        self.calls.side_effect = fail
        with self.assertRaises(SystemExit):
            self.run_cli("--session", "review")
        self.assertTrue(all(not q.reviews and q.resolution == "open" for q in self.state(2).questions))
        with self.assertRaises(LookupError):
            self.state(3)
        self.calls.side_effect = review_answer
        self.run_cli("--resume", "review")
        self.assertEqual(len(self.state(3).questions[0].reviews), 1)
