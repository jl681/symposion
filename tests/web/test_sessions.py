import json
import threading
from unittest.mock import patch

from symposion.mas.persistence.checkpoint import RoundCheckpoint

from tests.fixtures.live_api import LiveAPITestCase


class SessionTests(LiveAPITestCase):
    def test_live_before_commit_disconnect_and_concurrent_readers(self):
        blocked, release = threading.Event(), threading.Event()
        commit = RoundCheckpoint.commit

        def hold(cp, *args):
            blocked.set()
            if not release.wait(8):
                raise TimeoutError()
            return commit(cp, *args)

        with patch.object(RoundCheckpoint, "commit", hold):
            key = self.start(name="primary")
            try:
                self.assertTrue(blocked.wait(4))
                with self.request(key + "/events", stream=True) as first:
                    cursor = first.readline().decode().strip().removeprefix("id: ")
                    self.assertIn(b"debate.started", first.readline())
                with self.request(key + "/events", stream=True) as second:
                    self.assertIn(cursor, second.readline().decode())
                self.assertEqual(self.request(key)["rounds"], [])
                self.request(key + "/rounds/1/agents/epictetus", status=404)
                self.request(key + "/rounds/1/agents/epictetus/shared-memory", status=404)
                self.request(key + "/resume", {"live": True}, status=409)
            finally:
                release.set()
            tail = self.events(key, cursor)
        self.assertEqual(tail[0]["sequence"], 2)
        self.assertEqual(tail[-1]["event"], "debate.completed")
        self.assertEqual(tail, self.events(key)[1:])
        end = tail[-1]
        self.request(key + "/events", headers={"Last-Event-ID": f"{end['run_id']}:{end['sequence']}"},
                     status=204)
        self.assertEqual(len(self.request(key)["rounds"]), 3)
        self.request(key + "/resume", {"live": True}, status=409)

    def test_topologies_and_owner_isolation(self):
        for topology in ("independent", "centralized", "hybrid", "decentralized"):
            key = self.start(name=topology) if topology == "decentralized" else self.resume_saved(topology)
            self.assertEqual(self.events(key)[-1]["event"], "debate.completed")
            view = self.request(key)
            self.assertEqual(view["topology"], topology)
            self.assertEqual(view["status"], "completed")
            self.assertEqual(len(view["rounds"][0]["answers"]), 2)
            for answer in view["rounds"][0]["answers"]:
                info = self.request(key + "/rounds/1/agents/" + answer["agent_id"])
                self.assertEqual([p["id"] for p in info["passages"]], answer["citations"])
            for field in ("reading", "revision", "beliefs_after", "corpus_id", "config", "reason"):
                self.assertNotIn(f'"{field}":', json.dumps(view))
        self.assertEqual(len(self.request()), 4)
        bob = self.serve("bob")
        self.assertEqual(self.request(port=bob), [])
        self.request(key, port=bob, status=404)
        self.request(key + "/events", port=bob, status=404)
        self.request(key + "/resume", {"live": True}, port=bob, status=404)

    def test_resume_after_interruption(self):
        commit = RoundCheckpoint.commit

        def interrupt(cp, *args):
            if args[0].contexts[0].round_id == 2:
                raise RuntimeError("SECRET")
            return commit(cp, *args)

        with patch.object(RoundCheckpoint, "commit", interrupt):
            key = self.resume_saved("hybrid", memory="recall", memory_top_k=2)
            events = self.events(key)
        self.assertEqual(events[-1]["event"], "debate.failed")
        self.assertNotIn("SECRET", str(events))
        first = self.request(key)["rounds"]
        self.assertEqual(len(first), 1)
        self.port = self.serve("alice")
        self.assertEqual(self.events(key)[0]["event"], "stream.reset")
        self.request(key + "/resume", {"live": True, "memory": "full"}, status=422)
        self.request(key + "/resume", {"live": True, "topology": "decentralized"}, status=422)
        self.assertEqual(self.request(key + "/resume", {"live": True}, status=202)["memory"], "recall")
        resumed = self.events(key)
        self.assertEqual(resumed[0]["event"], "debate.resumed")
        self.assertEqual(resumed[-1]["event"], "debate.completed")
        self.assertNotEqual(events[0]["run_id"], resumed[0]["run_id"])
        self.assertEqual([e["round_id"] for e in resumed if e["event"] == "round.committed"], [2])
        view = self.request(key)
        self.assertEqual(view["topology"], "hybrid")
        saved = view["rounds"]
        self.assertEqual(saved[:1], first)
        self.assertEqual([len(r["metrics"]) for r in saved], [2, 3])
