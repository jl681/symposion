import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import replace
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from symposion.cli import main
from symposion.domain.profile import EPICTETUS_PROFILE, EPICURUS_PROFILE
from symposion.knowledge.corpus import Corpus
from symposion.mas.persistence.storage import DebateStore
from symposion.mas.runtime import Participant
from symposion.mas.topology.centralized import chair, run_centralized
from symposion.paths import PACKAGE
from tests.fixtures.debates import structured_turn
from tests.fixtures.responses import response
from tests.fixtures.saved_debates import seed_debate


class CentralizedTests(unittest.TestCase):
    def setUp(self):
        for stream in (redirect_stdout(StringIO()), redirect_stderr(StringIO())):
            stream.__enter__()
            self.addCleanup(stream.__exit__, None, None, None)
        self.roster = [Participant(p, Corpus(PACKAGE / "data" / p.agent_id))
                       for p in (EPICTETUS_PROFILE, EPICURUS_PROFILE)]
        self.client = Mock(model="fixture")
        self.a, self.b = [p.corpus.search("pain")[0].id for p in self.roster]

    def debate(self, node):
        choice = response("assign_challenges", reason="Chair private comparison",
                          epictetus=dict(node="t1", challenge="scope"),
                          epicurus=dict(node=node, challenge="evidence"))
        self.client.complete.side_effect = (
            structured_turn(self.a, "A thesis") + structured_turn(self.b, "B thesis")
            + [choice] + structured_turn(self.a, "A response") + structured_turn(self.b, "B response"))
        return run_centralized("Pain?", self.roster, self.client)

    def test_only_selected_claim_reaches_each_recipient(self):
        openings, plan, replies = self.debate("p1")
        calls = [str(c.args[0]["messages"]) for c in self.client.complete.call_args_list]
        self.assertEqual(len(calls), 13)
        self.assertEqual(plan.metrics["llm_calls"], 1)
        self.assertEqual(len(replies), 2)
        self.assertNotIn("A thesis", calls[3])
        self.assertIn("A thesis", calls[6])
        self.assertIn("B thesis", calls[6])
        for call in calls[7:10]:
            self.assertIn("B thesis", call)
            self.assertNotIn(self.b, call)
        for call in calls[10:]:
            self.assertIn("Evidence from " + self.a, call)
            self.assertNotIn("A thesis", call)
            self.assertNotIn("A response", call)
        self.assertNotIn("Chair private comparison", str(calls[7:]))

    def test_invalid_assignment_blocks_both_deliveries(self):
        _, plan, replies = self.debate("q1")
        self.assertTrue(plan.error)
        self.assertEqual(replies, ())
        self.assertEqual(self.client.complete.call_count, 7)

    def test_tampered_second_delivery_blocks_both_responses(self):
        def corrupt(*args, **kwargs):
            plan = chair(*args, **kwargs)
            first, second = plan.messages
            changed = replace(second, payload=replace(second.payload, excerpt="Forged"))
            return replace(plan, messages=(first, changed))

        with patch("symposion.mas.topology.centralized.chair", side_effect=corrupt):
            _, plan, replies = self.debate("p1")
        self.assertIn("Routing error", plan.error)
        self.assertEqual(plan.messages, ())
        self.assertEqual(replies, ())
        self.assertEqual(self.client.complete.call_count, 7)

    def test_reversed_roster_receives_tasks_by_address(self):
        self.roster.reverse()
        self.a, self.b = self.b, self.a
        _, plan, replies = self.debate("p1")
        self.assertEqual([r.agent_id for r in replies], ["epicurus", "epictetus"])
        self.assertEqual([t.recipient for t in plan.assignments], [r.agent_id for r in replies])
        calls = [str(c.args[0]["messages"]) for c in self.client.complete.call_args_list]
        self.assertIn("Evidence from " + self.b, calls[7])
        self.assertIn("A thesis", calls[10])
        self.assertNotIn("Chair private comparison", str(calls[7:]))

    def test_cli_replays_saved_chair_assignments(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "central.jsonl"
            db = Path(folder) / "sessions.db"
            seed_debate(DebateStore(db, "local"), "saved", "centralized")
            main(["debate", "--session-db", str(db), "--resume", "saved", "--metrics", "--transcript", str(path)])
            rows = list(map(json.loads, path.read_text().splitlines()))
        self.assertEqual({r["topology"] for r in rows}, {"centralized"})
        self.assertEqual([r["stage"] for r in rows], ["opening"] * 2 + ["assignment"] + ["response"] * 2)
        self.assertEqual(rows[2]["chair"]["assignments"][0]["source_message"], rows[1]["id"])
