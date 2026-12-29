import json
import sqlite3
from contextlib import closing
from unittest.mock import patch

from tests.fixtures.live_api import LiveAPITestCase


class BeliefHistoryTests(LiveAPITestCase):
    def test_beliefs_require_separate_consent_and_stop_at_requested_round(self):
        key = self.start(name="beliefs", topology="decentralized", belief_revision=True)
        events = self.events(key)
        self.assertEqual(events[-1]["event"], "debate.completed")
        view = self.request(key)
        self.assertTrue(view["tracks_beliefs"])
        for field in ("beliefs_after", "belief_id", "withdrawal", "trigger_ref"):
            self.assertNotIn(f'"{field}":', json.dumps([events, view]))
        path = key + "/rounds/2/agents/epictetus/beliefs"
        consent = {"confirm": True}
        self.request(path, consent, status=403)
        enabled = self.serve("alice", allow_diagnostics=True)
        self.request(path, {"confirm": False}, port=enabled, status=403)
        self.request(path, consent, port=self.serve("bob", allow_diagnostics=True), status=404)
        self.request(path.replace("/2/", "/4/"), consent, port=enabled, status=404)
        self.request(path.replace("epictetus", "mill"), consent, port=enabled, status=404)
        history = self.request(path, consent, port=enabled)
        self.assertEqual([(r["round_id"], r["operation"]) for r in history], [(1, "opening"), (2, "retain")])
        self.assertEqual(history[0]["id"], history[1]["id"])
        self.assertEqual([e["version"] for e in history], [1, 1])
        self.assertEqual(history[0]["source_message"], history[1]["source_message"])
        self.assertEqual(history[0]["claim"], history[1]["previous"])
        self.assertEqual(history[1]["trigger_message"], "1-epicurus")
        self.assertNotIn("reason", json.dumps(history))
        plain = self.start(name="no-beliefs")
        self.events(plain)
        self.request(path.replace(key, plain), consent, port=enabled, status=404)

    def test_evolution_verifies_only_the_selected_speaker_and_committed_prefix(self):
        key = self.start(name="history", topology="decentralized", belief_revision=True)
        self.assertEqual(self.events(key)[-1]["event"], "debate.completed")
        port = self.serve("alice", allow_diagnostics=True)
        path = key + "/rounds/3/agents/epicurus/beliefs"
        consent = {"confirm": True}
        history = self.request(path, consent, port=port)
        self.assertEqual([entry["trigger_message"] for entry in history[1:]], ["1-epictetus", "2-epictetus"])
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("""UPDATE debate_memories SET payload='SECRET'
                          WHERE private_agent_id='epicurus' AND round_id=3""")
        self.assertNotIn(b"SECRET", self.request(path, consent, port=port, status=409))
        self.assertEqual(self.request(path.replace("/3/", "/2/"), consent, port=port), history[:2])
        other = self.request(path.replace("epicurus", "epictetus"), consent, port=port)
        self.assertEqual(other[-1]["trigger_message"], "2-epicurus")

    def test_resume_retains_the_last_committed_version_with_a_fresh_trigger(self):
        from dataclasses import replace
        from symposion.mas.deliberation.beliefs import Operation, propose_revision

        def clarify_then_interrupt(*args, **kwargs):
            revision = propose_revision(*args, **kwargs)
            if revision.trigger_message.startswith("2-"):
                raise RuntimeError("Interrupted before round 3 committed")
            return replace(revision, operation=Operation.CLARIFY,
                           statement="The scope of pain needs to be specified.")

        with patch("symposion.mas.runtime.propose_revision", clarify_then_interrupt):
            key = self.start(name="evolution", topology="decentralized", belief_revision=True)
            self.assertEqual(self.events(key)[-1]["event"], "debate.failed")
        self.port = self.serve("alice", allow_diagnostics=True)
        path = key + "/rounds/3/agents/epictetus/beliefs"
        consent = {"confirm": True}
        self.request(path, consent, status=404)
        prefix = self.request(path.replace("/3/", "/2/"), consent)
        self.assertEqual([(e["operation"], e["version"]) for e in prefix], [("opening", 1), ("clarify", 2)])
        self.request(key + "/resume", {"live": True}, status=202)
        self.assertEqual(self.events(key)[-1]["event"], "debate.completed")
        history = self.request(path, consent)
        self.assertEqual(history[:-1], prefix)
        retained = history[-1]
        self.assertEqual((retained["operation"], retained["version"]), ("retain", 2))
        self.assertEqual((retained["source_message"], retained["trigger_message"]), ("2-epictetus", "2-epicurus"))

    def test_history_keeps_a_withdrawn_claim_separate_from_its_statement(self):
        from dataclasses import replace
        from symposion.mas.deliberation.beliefs import Operation, propose_revision

        def withdraw(*args, **kwargs):
            revision = propose_revision(*args, **kwargs)
            if revision.operation is None:
                return revision
            return replace(revision, operation=Operation.RETRACT,
                           statement="The scope of pain needs to be specified.")

        with patch("symposion.mas.runtime.propose_revision", withdraw):
            key = self.start(name="withdrawal", topology="decentralized", belief_revision=True)
            self.assertEqual(self.events(key)[-1]["event"], "debate.completed")
        history = self.request(key + "/rounds/3/agents/epictetus/beliefs", {"confirm": True},
                               port=self.serve("alice", allow_diagnostics=True))
        opening, withdrawn = history
        self.assertEqual((opening["version"], withdrawn["version"]), (1, 2))
        self.assertEqual(withdrawn["operation"], "retract")
        self.assertFalse(withdrawn["active"])
        self.assertEqual(withdrawn["claim"], opening["claim"])
        self.assertNotEqual(withdrawn["withdrawal"], opening["claim"])
        self.assertEqual(withdrawn["source_message"], "2-epictetus")
        port = self.serve("alice", allow_diagnostics=True)
        path = key + "/rounds/3/agents/epictetus/memory"
        after = self.request(path, {"confirm": True}, port=port)
        self.assertEqual([r["kind"] for r in after["records"]], ["peer_reading", "peer_reading"])
        before = self.request(path.replace("/3/", "/1/"), {"confirm": True}, port=port)
        self.assertEqual(before["records"][0]["claim"], opening["claim"])
