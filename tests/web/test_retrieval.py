import json
import sqlite3
from contextlib import closing

from tests.fixtures.live_api import LiveAPITestCase


class RetrievalTraceTests(LiveAPITestCase):
    def test_retrieval_trace_is_private_scoped_and_uses_only_pre_answer_memory(self):
        key = self.start(name="trace", topology="decentralized", belief_revision=True, memory="recall")
        events = self.events(key)
        self.assertEqual(events[-1]["event"], "debate.completed")
        turn = key + "/rounds/3/agents/epictetus"
        path = turn + "/retrieval-trace"
        consent = {"confirm": True}
        self.request(path, consent, status=403)
        enabled = self.serve("alice", allow_diagnostics=True)
        self.request(path, {"confirm": False}, port=enabled, status=403)
        self.request(path, {"confirm": 1}, port=enabled, status=422)
        self.request(path, consent, port=self.serve("bob", allow_diagnostics=True), status=404)
        for bad in (path.replace("epictetus", "chair"), path.replace("/3/", "/4/")):
            self.request(bad, consent, port=enabled, status=404)
        public = json.dumps([events, self.request(key), self.request(), self.request(turn),
                             self.request(turn + "/shared-memory"), self.request(turn, port=enabled)])
        for field in ("retrieval_trace", "candidates", "focus_overlap", "memory_chars", "memory_id"):
            self.assertNotIn(field, public)

        data = self.request(path, consent, port=enabled)
        self.assertEqual((data["agent_id"], data["round_id"], data["scripted"]), ("epictetus", 3, False))
        self.assertEqual((data["memory_top_k"], data["max_memory_chars"]), (3, 2048))
        self.assertTrue(data["recall_ran"])
        rows = data["candidates"]
        self.assertEqual(len(rows), 7)
        self.assertTrue(all(r["recorded_round"] < 3 for r in rows))
        self.assertEqual({r["outcome"] for r in rows}, {"window", "included", "revision", "no_match"})
        item, = (r for r in rows if r["outcome"] == "included")
        self.assertEqual((item["kind"], item["recorded_round"], item["rank"]), ("peer_reading", 2, 3))
        self.assertEqual(item["sources"], [{"message_id": "1-epicurus", "ref_id": "p1"}])
        self.assertEqual(data["memory_chars"], item["chars"])
        for field in ("Reason:", "memory_id", "private_agent_id", "belief_id", "memory_json"):
            self.assertNotIn(field, json.dumps(data))
        other = self.request(path.replace("epictetus", "epicurus"), consent, port=enabled)
        reading, = (r for r in other["candidates"] if r["kind"] == "peer_reading")
        self.assertEqual(reading["sources"][0]["message_id"], "1-epictetus")

        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("""UPDATE debate_turns SET payload=json_set(payload,
                          '$.payload.retrieval_trace.decisions[0].memory_id', 'SECRET')
                          WHERE agent_id='epictetus' AND round_id=3""")
        error = self.request(path, consent, port=enabled, status=409)
        self.assertNotIn(b"SECRET", error)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("""UPDATE debate_turns SET payload=json_remove(payload, '$.payload.retrieval_trace')
                          WHERE agent_id='epictetus' AND round_id=3""")
        self.assertEqual(self.request(path, consent, port=enabled),
                         {"agent_id": "epictetus", "round_id": 3, "status": "missing"})

    def test_retrieval_separates_disabled_recall_from_zero_items_fitting(self):
        enabled = self.serve("alice", allow_diagnostics=True)
        for mode in ("full", "window", "recall"):
            options = dict(max_memory_chars=1) if mode == "recall" else {}
            key = self.start(name=mode, topology="decentralized", belief_revision=True, memory=mode, **options)
            self.assertEqual(self.events(key)[-1]["event"], "debate.completed")
            for n in (1, 2, 3):
                data = self.request(key + f"/rounds/{n}/agents/epictetus/retrieval-trace",
                                    {"confirm": True}, port=enabled)
                ran = mode == "recall" and n == 3
                self.assertEqual((data["status"], data["memory"], data["recall_ran"]),
                                 ("recorded", mode, ran))
                self.assertEqual(data["memory_chars"], 0)
                if ran:
                    self.assertIn("budget", [r["outcome"] for r in data["candidates"]])
                else:
                    self.assertEqual(data["candidates"], [])
