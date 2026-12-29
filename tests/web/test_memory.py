import json
import sqlite3
from contextlib import closing

from tests.fixtures.live_api import LiveAPITestCase


class MemoryTests(LiveAPITestCase):
    def test_shared_memory_is_public_evidence_bounded_by_owner_reader_and_round(self):
        key = self.start(name="agreement", topology="decentralized", belief_revision=True)
        self.assertEqual(self.events(key)[-1]["event"], "debate.completed")
        path = key + "/rounds/3/agents/epictetus/shared-memory"
        data = self.request(path)
        self.assertEqual(set(data), {"reader_id", "through_round", "records"})
        self.assertEqual((data["reader_id"], data["through_round"]), ("epictetus", 3))
        for record in data["records"]:
            self.assertEqual(set(record), {"kind", "round_id", "text", "sources"})
        self.assertEqual(sum(r["kind"] == "issue" for r in data["records"]), 6)
        agreement, = [r for r in data["records"] if r["kind"] == "agreement"]
        # Round three repeats the words but has no new endorsements.
        self.assertEqual(agreement["round_id"], 2)
        self.assertEqual(agreement["sources"], [
            {"message_id": "2-epictetus", "ref_id": "t1"},
            {"message_id": "2-epicurus", "ref_id": "t1"},
        ])
        before = self.request(path.replace("/3/", "/1/"))
        self.assertEqual([r["kind"] for r in before["records"]], ["issue", "issue"])
        self.request(path, port=self.serve("bob"), status=404)
        self.request(path.replace("/3/", "/4/"), status=404)
        for invalid in ("chair", "mill", "@runtime", "user"):
            self.request(path.replace("epictetus", invalid), status=404)
        self.request(key + "/rounds/3/agents/epictetus/memory", {"confirm": True}, status=403)

        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("UPDATE debate_memories SET payload='SECRET' WHERE private_agent_id IS NOT NULL")
            db.execute("UPDATE debate_turns SET payload='SECRET'")
        self.assertEqual(self.request(path), data)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("UPDATE debate_memories SET payload='SECRET' WHERE kind='agreement'")
        self.assertNotIn(b"SECRET", self.request(path, status=409))
        self.assertEqual(self.request(path.replace("/3/", "/1/")), before)

    def test_shared_memory_respects_opening_routes_and_excludes_assignments(self):
        for topology in ("centralized", "hybrid"):
            key = self.start(name=topology, topology=topology)
            self.assertEqual(self.events(key)[-1]["event"], "debate.completed")
            path = key + "/rounds/2/agents/epicurus/shared-memory"
            records = self.request(path)["records"]
            chair = self.request(path.replace("epicurus", "chair"))["records"]
            self.assertEqual([r["round_id"] for r in chair], [1, 1])
            if topology == "hybrid":
                self.assertEqual(records, chair)
            else:
                issue, = records
                self.assertEqual(issue["sources"], [{"message_id": "1-epicurus", "ref_id": "q1"}])
        key = self.start(name="independent", topology="independent")
        self.events(key)
        self.assertEqual(self.request(key + "/rounds/1/agents/epictetus/shared-memory")["records"], [])

    def test_memory_requires_consent_and_one_committed_speaker(self):
        key = self.start(name="memory", topology="decentralized", belief_revision=True, memory="recall")
        events = self.events(key)
        self.assertEqual(events[-1]["event"], "debate.completed")
        path = key + "/rounds/2/agents/epictetus/memory"
        consent = {"confirm": True}
        self.request(path, consent, status=403)
        enabled = self.serve("alice", allow_diagnostics=True)
        self.request(path, {"confirm": False}, port=enabled, status=403)
        self.request(path, {"confirm": "true"}, port=enabled, status=422)
        self.request(path, consent, port=self.serve("bob", allow_diagnostics=True), status=404)
        for bad in (path.replace("epictetus", "mill"), path.replace("/2/", "/4/")):
            self.request(bad, consent, port=enabled, status=404)

        data = self.request(path, consent, port=enabled)
        self.assertEqual((data["owner_id"], data["through_round"]), ("epictetus", 2))
        belief, reading = data["records"]
        self.assertEqual((belief["kind"], belief["subject_id"], belief["round_id"]),
                         ("belief", "epictetus", 1))
        self.assertEqual((belief["source_message"], belief["source_ref"]), ("1-epictetus", "t1"))
        self.assertEqual((reading["kind"], reading["subject_id"], reading["round_id"]),
                         ("peer_reading", "epicurus", 2))
        self.assertEqual((reading["source_message"], reading["source_ref"]), ("1-epicurus", "p1"))
        self.assertEqual(set(reading), {"kind", "subject_id", "round_id", "source_message", "source_ref",
                                        "thesis", "qualifications", "uncertainty"})
        self.assertNotIn("Reason:", json.dumps(data))
        opening = self.request(path.replace("/2/", "/1/"), consent, port=enabled)
        self.assertEqual(opening["records"], [belief])
        other = self.request(path.replace("epictetus", "epicurus"), consent, port=enabled)
        self.assertEqual(other["records"][1]["subject_id"], "epictetus")
        public = json.dumps([events, self.request(key), self.request(), self.request(path[:-7])])
        for field in ("peer_reading", "owner_id", "through_round", "private_agent_id"):
            self.assertNotIn(f'"{field}"', public)

    def test_memory_verifies_only_the_selected_prefix_and_reader(self):
        key = self.start(name="readings", topology="decentralized", peer_understanding=True)
        self.assertEqual(self.events(key)[-1]["event"], "debate.completed")
        enabled = self.serve("alice", allow_diagnostics=True)
        consent = {"confirm": True}
        path = key + "/rounds/3/agents/epicurus/memory"
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("""UPDATE debate_memories SET payload='SECRET'
                          WHERE private_agent_id='epicurus' AND round_id=3""")
        error = self.request(path, consent, port=enabled, status=409)
        self.assertNotIn(b"SECRET", error)
        earlier = self.request(path.replace("/3/", "/2/"), consent, port=enabled)
        self.assertEqual([r["kind"] for r in earlier["records"]], ["peer_reading"])
        other = self.request(path.replace("epicurus", "epictetus"), consent, port=enabled)
        self.assertEqual([r["round_id"] for r in other["records"]], [2, 3])
        plain = self.start(name="no-private-records")
        self.events(plain)
        data = self.request(plain + "/rounds/1/agents/epicurus/memory", consent, port=enabled)
        self.assertEqual(data["records"], [])
