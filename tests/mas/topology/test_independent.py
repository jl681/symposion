import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from symposion.domain.profile import EPICTETUS_PROFILE, EPICURUS_PROFILE
from symposion.cli import main
from symposion.knowledge.corpus import Corpus
from symposion.mas.persistence.storage import DebateStore
from symposion.mas.runtime import Participant
from symposion.mas.topology.independent import run_independent
from symposion.paths import PACKAGE

from tests.fixtures.debates import opening
from tests.fixtures.saved_debates import seed_debate


class IndependentTests(unittest.TestCase):
    def setUp(self):
        self.roster = [Participant(p, Corpus(PACKAGE / "data" / p.agent_id))
                       for p in (EPICTETUS_PROFILE, EPICURUS_PROFILE)]
        self.keys = [p.corpus.search("pain")[0].id for p in self.roster]
        self.client = Mock(model="test")
        self.out, self.err = StringIO(), StringIO()
        for stream in (redirect_stdout(self.out), redirect_stderr(self.err)):
            stream.__enter__()
            self.addCleanup(stream.__exit__, None, None, None)

    def test_same_question_private_evidence_and_separate_costs(self):
        self.client.complete.side_effect = opening(self.keys[0], 5) + opening(self.keys[1], 8)
        results = run_independent("Pain?", self.roster, self.client)
        self.assertEqual([r.agent_id for r in results], ["epictetus", "epicurus"])
        self.assertEqual([r.metrics["input_tokens"] for r in results], [15, 24])
        self.assertEqual(self.client.complete.call_count, 6)
        for i, result in enumerate(results):
            self.assertEqual(result.answer.citations, (self.keys[i],))
            self.assertEqual(result.metrics["actions"], ["search", "read", "answer"])
            self.assertEqual(result.metrics["llm_calls"], 3)
            for call in self.client.complete.call_args_list[3*i:3*i+3]:
                request = call.args[0]
                self.assertEqual(len(request["messages"]), 2)
                self.assertIn("Pain?", request["messages"][1]["content"])
                self.assertNotIn(self.keys[1-i], json.dumps(request))
                self.assertNotIn("Private interpretation", json.dumps(request))
                self.assertNotIn("answer_from_memory", json.dumps(request))

    def test_preflight_before_any_model_call(self):
        a, b = self.roster
        for roster in ([a], [a, a], [a, Participant(b.profile, a.corpus)]):
            with self.assertRaises(ValueError):
                run_independent("Pain?", roster, self.client)
        self.client.complete.assert_not_called()

    def test_foreign_citation_fails_one_opening(self):
        calls = opening(self.keys[0], 3)
        calls[-1] = opening(self.keys[1], 3)[-1]
        self.client.complete.side_effect = calls + [calls[-1]] + opening(self.keys[1], 4)
        first, second = run_independent("Pain?", self.roster, self.client)
        self.assertIn("Unread citation", first.error)
        self.assertIsNone(first.answer)
        self.assertEqual(second.answer.citations, (self.keys[1],))

    def test_cli_resume_partial_failure_keeps_success_and_signals_failure(self):
        self.client.complete.side_effect = [OSError("offline")] + opening(self.keys[1], 4)
        with TemporaryDirectory() as folder, patch("symposion.cli.debate.ModelClient.configure",
                                                   return_value=self.client):
            path = Path(folder) / "sessions.db"
            seed_debate(DebateStore(path, "local"), "saved", "independent", stop_after=0)
            with self.assertRaises(SystemExit) as exc:
                main(["debate", "--session-db", str(path), "--resume", "saved", "--live", "--metrics"])
        self.assertEqual(exc.exception.code, 1)
        self.assertIn("epictetus failed", self.err.getvalue())
        self.assertIn(self.keys[1], self.out.getvalue())
        rows = [json.loads(s) for s in self.err.getvalue().splitlines() if s.startswith("{")]
        self.assertEqual([r["request_errors"] for r in rows], [1, 0])

    def test_completed_openings_replay_but_cannot_be_exported_as_an_exchange(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "sessions.db"
            transcript = Path(folder) / "exchange.jsonl"
            seed_debate(DebateStore(path, "local"), "saved", "independent")
            args = ["debate", "--session-db", str(path), "--resume", "saved"]
            main(args)
            self.assertIn("Saved debate replay (no model calls) | independent", self.out.getvalue())
            for key in self.keys:
                self.assertIn(key, self.out.getvalue())
            with self.assertRaises(SystemExit) as error:
                main([*args, "--transcript", str(transcript)])
            self.assertEqual(error.exception.code, 2)
            self.assertFalse(transcript.exists())

    def test_no_implicit_model_calls(self):
        with patch("symposion.models.client.ModelClient.configure") as configure, self.assertRaises(SystemExit):
            main(["debate", "--metrics"])
        configure.assert_not_called()

    def test_reversed_roster_preserves_private_request_boundaries(self):
        reversed_roster = list(reversed(self.roster))
        reversed_keys = list(reversed(self.keys))
        self.client.complete.side_effect = opening(reversed_keys[0], 6) + opening(reversed_keys[1], 9)

        results = run_independent("Pain?", reversed_roster, self.client)

        self.assertEqual([result.agent_id for result in results], ["epicurus", "epictetus"])
        self.assertEqual([result.answer.citations for result in results],
                         [(reversed_keys[0],), (reversed_keys[1],)])
        for index, result in enumerate(results):
            calls = self.client.complete.call_args_list[index * 3:index * 3 + 3]
            self.assertEqual(result.metrics["llm_calls"], 3)
            self.assertEqual(result.metrics["actions"], ["search", "read", "answer"])
            for call in calls:
                request = call.args[0]
                payload = json.dumps(request)
                self.assertIn(reversed_roster[index].profile.name, request["messages"][0]["content"])
                self.assertIn("Pain?", request["messages"][1]["content"])
                if call is not calls[0]:
                    self.assertIn(reversed_keys[index], payload)
                self.assertNotIn(reversed_keys[1-index], payload)
                self.assertNotIn("Private interpretation", payload)
