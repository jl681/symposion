"""Exercise real HTTP streaming with the optional UI dependencies and no provider."""

import asyncio
import json
import sqlite3
import threading
import time
import unittest
from contextlib import closing, redirect_stdout
from http.client import HTTPConnection
from importlib.util import find_spec
from io import StringIO
from pathlib import Path
from socket import socket
from tempfile import TemporaryDirectory
from unittest.mock import patch

from symposion.mas.checkpoint import RoundCheckpoint
from symposion.mas.events import RuntimeEvent
from symposion.web.stream import EventBuffer


class BufferTests(unittest.IsolatedAsyncioTestCase):
    async def test_eviction_and_cursor_replay(self):
        buffer = EventBuffer(capacity=2)
        for i in range(1, 4):
            buffer.append(RuntimeEvent("d", "run", "independent", i, 0,
                                       "debate.completed" if i == 3 else "agent.started"))
        buffer.close()
        for cursor in (None, "run:0", "wrong:1", "run:9", "run:not-an-id"):
            rows = [row async for row in buffer.read(cursor)]
            self.assertEqual(len(rows), 1)
            self.assertIn("stream.reset", rows[0])
        rows = [row async for row in buffer.read("run:1")]
        self.assertEqual([row.splitlines()[0] for row in rows], ["id: run:2", "id: run:3"])

    async def test_slow_reader_cannot_miss_a_wakeup(self):
        buffer = EventBuffer()
        buffer.append(RuntimeEvent("d", "run", "independent", 1, 0, "debate.started"))
        reader = buffer.read()
        await reader.__anext__()
        buffer.append(RuntimeEvent("d", "run", "independent", 2, 0, "round.started"))
        other = buffer.read()
        await other.__anext__()
        self.assertIn("round.started", await asyncio.wait_for(reader.__anext__(), 1))
        await reader.aclose()
        await other.aclose()

    async def test_failure_before_first_event_is_redacted(self):
        def fail(observe):
            raise RuntimeError("SECRET")

        buffer = EventBuffer()
        await buffer.run(fail)
        frames = [row async for row in buffer.read()]
        self.assertIn("stream.failed", frames[0])
        self.assertNotIn("SECRET", str(frames))


@unittest.skipUnless(find_spec("fastapi") and find_spec("uvicorn"), "Install the ui extra")
class LiveAPITests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "debates.db"
        output = redirect_stdout(StringIO())
        output.__enter__()
        self.addCleanup(output.__exit__, None, None, None)
        self.port = self.serve("alice")

    def serve(self, owner, **options):
        import uvicorn
        from symposion.web.api import create_app

        sock = socket()
        self.addCleanup(sock.close)
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        server = uvicorn.Server(uvicorn.Config(create_app(self.path, user_id=owner, **options),
                                                log_level="error", ws="none", proxy_headers=False))
        worker = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        worker.start()

        def stop():
            server.should_exit = True
            worker.join(5)
            self.assertFalse(worker.is_alive())

        self.addCleanup(stop)
        for _ in range(500):
            if server.started:
                return port
            time.sleep(.01)
        self.fail("Server startup timed out")

    def request(self, path="", data=None, *, status=200, headers=None, port=None, stream=False):
        conn = HTTPConnection("127.0.0.1", port or self.port, timeout=5)
        self.addCleanup(conn.close)
        conn.request("GET" if data is None else "POST", "/api/debates" + path,
                     None if data is None else json.dumps(data),
                     {"Content-Type": "application/json", "Connection": "close", **(headers or {})})
        response = conn.getresponse()
        self.assertEqual(response.status, status)
        if stream:
            self.assertIn("text/event-stream", response.headers["Content-Type"])
            return response
        with closing(response):
            raw = response.read()
            return json.loads(raw) if raw and status < 400 else raw

    def events(self, key, cursor=None):
        with self.request(key + "/events", stream=True,
                          headers={"Last-Event-ID": cursor} if cursor else {}) as response:
            return [json.loads(line[6:]) for line in response if line.startswith(b"data: ")]

    def start(self, **options):
        info = self.request(data=options, status=202)
        return "/" + info["debate_id"]

    def test_browser_options_match_scripted_launch(self):
        with closing(HTTPConnection("127.0.0.1", self.port, timeout=5)) as conn:
            conn.request("GET", "/api/workspace")
            response = conn.getresponse()
            self.assertEqual(response.status, 200)
            options = json.load(response)
        self.assertEqual(set(options), {"allow_live", "allow_diagnostics", "agents", "question", "providers"})
        self.assertFalse(options["allow_live"])
        self.assertFalse(options["allow_diagnostics"])
        self.assertIn("deepseek", options["providers"])
        key = self.start(name="Browser", agents=options["agents"][:2], live=False)
        self.assertEqual(self.events(key)[-1]["event"], "debate.completed")
        saved = self.request(key)
        self.assertEqual(saved["question"], options["question"])
        self.assertEqual(saved["provider"], "deepseek")
        self.assertEqual(saved["model"], self.request()[0]["model"])
        self.assertEqual(saved["memory"], "full")

    def test_session_memory_mode_is_visible_without_private_settings(self):
        from symposion.web.sessions import summary
        from symposion.mas.storage import DebateStore
        from dataclasses import replace

        info = self.request(data=dict(name="Recent", memory="window", window_size=2), status=202)
        key = "/" + info["debate_id"]
        self.assertEqual(self.events(key)[-1]["event"], "debate.completed")
        for session in (info, self.request(key), self.request()[0]):
            self.assertEqual(session["memory"], "window")
            self.assertNotIn("window_size", session)
        saved = DebateStore(self.path, "alice").load("Recent")
        self.assertEqual(saved.config["window_size"], 2)
        self.assertEqual(summary(replace(saved, config={}))["memory"], "full")
        self.assertIsNone(summary(replace(saved, config={"memory": "SECRET"}))["memory"])

    def test_context_limits_are_private_and_validated_before_launch(self):
        from symposion.mas.storage import DebateStore

        for options in (dict(memory="window", max_memory_chars=10), dict(window_size=1),
                        dict(memory="recall", window_size=True), dict(memory="recall", memory_top_k=0)):
            self.request(data=dict(name="invalid", **options), status=422)
        self.assertEqual(self.request(), [])
        key = self.start(name="recall", topology="decentralized", belief_revision=True,
                         memory="recall", memory_top_k=1)
        events = self.events(key)
        self.assertEqual(events[-1]["event"], "debate.completed")
        saved = DebateStore(self.path, "alice").load("recall")
        self.assertEqual(saved.config["memory"], "recall")
        self.assertEqual(saved.config["max_memory_chars"], 2048)
        self.assertEqual(saved.config["window_size"], 1)
        self.assertEqual(saved.config["memory_top_k"], 1)
        self.assertEqual(self.request(key)["memory"], "recall")
        public = json.dumps([events, self.request(key), self.request()])
        for name in ("debate_memory", "peer_reading/", "window_size", "memory_chars", "memory_top_k"):
            self.assertNotIn(name, public)

    def test_live_before_commit_disconnect_and_concurrent_readers(self):
        blocked, release = threading.Event(), threading.Event()
        commit = RoundCheckpoint.commit

        def hold(cp, *args):
            blocked.set()
            if not release.wait(8):
                raise TimeoutError()
            return commit(cp, *args)

        with patch.object(RoundCheckpoint, "commit", hold):
            key = self.start(name="hybrid")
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
                self.request(key + "/resume", {}, status=409)
            finally:
                release.set()
            tail = self.events(key, cursor)
        self.assertEqual(tail[0]["sequence"], 2)
        self.assertEqual(tail[-1]["event"], "debate.completed")
        self.assertEqual(tail, self.events(key)[1:])
        end = tail[-1]
        self.request(key + "/events", headers={"Last-Event-ID": f"{end['run_id']}:{end['sequence']}"},
                     status=204)
        self.assertEqual(len(self.request(key)["rounds"]), 2)
        self.request(key + "/resume", {}, status=409)

    def test_topologies_and_owner_isolation(self):
        for topology in ("independent", "centralized", "hybrid", "decentralized"):
            key = self.start(name=topology, topology=topology, belief_revision=topology == "decentralized")
            self.assertEqual(self.events(key)[-1]["event"], "debate.completed")
            view = self.request(key)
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
        self.request(key + "/resume", {}, port=bob, status=404)

    def test_topology_routes_use_commit_round_and_preserve_recipients(self):
        for topology, counts in {
            "independent": [(0, 0)],
            "decentralized": [(2, 2), (2, 2), (2, 2)],
            "centralized": [(2, 2), (2, 2)],
            "hybrid": [(2, 4), (2, 2)],
        }.items():
            with self.subTest(topology=topology):
                key = self.start(name=topology, topology=topology)
                events = self.events(key)
                rounds = self.request(key)["rounds"]
                self.assertEqual(len(rounds), len(counts))
                for row, (messages, deliveries) in zip(rounds, counts):
                    routes = row["messages"]
                    self.assertEqual(len(routes), messages)
                    self.assertEqual(sum(len(m["recipient_ids"]) for m in routes), deliveries)
                    self.assertCountEqual(
                        [(m["id"], m["sender_id"], m["recipient_ids"]) for m in routes],
                        [(e["message_id"], e["agent_id"], e["recipient_ids"]) for e in events
                         if e["event"] == "message.published" and e["round_id"] == row["round_id"]])
                if topology in ("centralized", "hybrid"):
                    openings = {m["id"] for m in rounds[0]["messages"]}
                    for task in rounds[1]["messages"]:
                        self.assertEqual(task["sender_id"], "chair")
                        self.assertEqual(task["recipient_ids"], [task["payload"]["recipient"]])
                        self.assertIn(task["payload"]["source_message"], openings)
                        self.assertTrue(task["payload"]["excerpt"])

    def test_metrics_exclude_nested_usage_and_private_diagnostics(self):
        from symposion.web.sessions import public_metrics

        metrics = public_metrics("speaker", {
            "llm_calls": 5, "input_tokens": None, "output_tokens": 0,
            "peer_understanding": {"llm_calls": 2}, "correction_reasons": ["SECRET"],
            "turn_ms": 7.5, "cache_hits": True, "llm_ms": -1, "request_errors": "SECRET",
        })
        self.assertEqual(metrics["llm_calls"], 5)
        self.assertEqual(metrics["turn_ms"], 7.5)
        self.assertEqual(metrics["output_tokens"], 0)
        for key in ("input_tokens", "cache_hits", "llm_ms", "request_errors"):
            self.assertIsNone(metrics[key])
        self.assertNotIn("SECRET", str(metrics))
        self.assertNotIn("peer_understanding", metrics)

        for topology in ("hybrid", "decentralized"):
            key = self.start(name=topology, topology=topology, dynamic_termination=topology == "decentralized")
            self.assertEqual(self.events(key)[-1]["event"], "debate.completed")
            rounds = self.request(key)["rounds"]
            for row in rounds:
                speakers = [m for m in row["metrics"] if m["actor"] in ("epictetus", "epicurus")]
                self.assertEqual(len(speakers), 2)
                for m in speakers:
                    self.assertEqual(m["llm_calls"], 0)
                    self.assertGreaterEqual(m["turn_ms"], 0)
                    self.assertEqual(m["correction_count"], 0)
                    self.assertEqual(m["rejection_count"], 0)
            extra = "chair" if topology == "hybrid" else "orchestrator"
            self.assertEqual([m["actor"] for m in rounds[1]["metrics"]].count(extra), 1)

    def test_inspector_scope_evidence_and_private_opt_in(self):
        key = self.start(name="inspect", topology="decentralized", belief_revision=True)
        self.assertEqual(self.events(key)[-1]["event"], "debate.completed")
        path = key + "/rounds/2/agents/epictetus"
        public = self.request(path)
        self.assertEqual(set(public), {"tools", "passages"})
        self.assertEqual(public["tools"], ["search", "read", "answer"])
        answer = self.request(key)["rounds"][1]["answers"][0]
        self.assertEqual([p["id"] for p in public["passages"]], answer["citations"])
        self.assertTrue(public["passages"][0]["text"])
        with patch("symposion.web.sessions.Corpus.fingerprint", return_value="changed"):
            self.assertEqual(self.request(path)["passages"], [])
        self.request(path.replace("epictetus", "mill"), status=404)
        self.request(path.replace("/2/", "/99/"), status=404)
        private = path + "/diagnostics"
        self.request(private, {"confirm": True}, status=403)
        enabled = self.serve("alice", allow_diagnostics=True)
        self.request(private, {"confirm": False}, port=enabled, status=403)
        self.request(private, {"confirm": 1}, port=enabled, status=422)
        data = self.request(private, {"confirm": True}, port=enabled)
        self.assertIn("thesis", data["reading"])
        self.assertIn("act", data["decision"])
        self.assertNotIn('"reason":', json.dumps(data))
        self.assertEqual(self.request(path, port=enabled), public)
        other = self.serve("bob", allow_diagnostics=True)
        self.request(path, port=other, status=404)
        self.request(private, {"confirm": True}, port=other, status=404)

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
        self.assertEqual((data["agent_id"], data["round_id"], data["scripted"]), ("epictetus", 3, True))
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
        from symposion.mas.beliefs import Operation, propose_revision

        def clarify_then_interrupt(*args, **kwargs):
            revision = propose_revision(*args, **kwargs)
            if revision.trigger_message.startswith("2-"):
                raise RuntimeError("Interrupted before round 3 committed")
            return replace(revision, operation=Operation.CLARIFY,
                           statement="Scripted clarification: the scope of pain needs to be specified.")

        with patch("symposion.mas.runtime.propose_revision", clarify_then_interrupt):
            key = self.start(name="evolution", topology="decentralized", belief_revision=True)
            self.assertEqual(self.events(key)[-1]["event"], "debate.failed")
        self.port = self.serve("alice", allow_diagnostics=True)
        path = key + "/rounds/3/agents/epictetus/beliefs"
        consent = {"confirm": True}
        self.request(path, consent, status=404)
        prefix = self.request(path.replace("/3/", "/2/"), consent)
        self.assertEqual([(e["operation"], e["version"]) for e in prefix], [("opening", 1), ("clarify", 2)])
        self.request(key + "/resume", {}, status=202)
        self.assertEqual(self.events(key)[-1]["event"], "debate.completed")
        history = self.request(path, consent)
        self.assertEqual(history[:-1], prefix)
        retained = history[-1]
        self.assertEqual((retained["operation"], retained["version"]), ("retain", 2))
        self.assertEqual((retained["source_message"], retained["trigger_message"]), ("2-epictetus", "2-epicurus"))

    def test_history_keeps_a_withdrawn_claim_separate_from_its_statement(self):
        from dataclasses import replace
        from symposion.mas.beliefs import Operation, propose_revision

        def withdraw(*args, **kwargs):
            revision = propose_revision(*args, **kwargs)
            if revision.operation is None:
                return revision
            return replace(revision, operation=Operation.RETRACT,
                           statement="Scripted clarification: the scope of pain needs to be specified.")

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

    def test_resume_after_interruption(self):
        commit = RoundCheckpoint.commit

        def interrupt(cp, *args):
            if args[0].contexts[0].round_id == 2:
                raise RuntimeError("SECRET")
            return commit(cp, *args)

        with patch.object(RoundCheckpoint, "commit", interrupt):
            key = self.start(name="restart", memory="recall", memory_top_k=2)
            events = self.events(key)
        self.assertEqual(events[-1]["event"], "debate.failed")
        self.assertNotIn("SECRET", str(events))
        first = self.request(key)["rounds"]
        self.assertEqual(len(first), 1)
        self.port = self.serve("alice")
        self.assertEqual(self.events(key)[0]["event"], "stream.reset")
        self.request(key + "/resume", {"memory": "full"}, status=422)
        self.assertEqual(self.request(key + "/resume", {}, status=202)["memory"], "recall")
        resumed = self.events(key)
        self.assertEqual(resumed[0]["event"], "debate.resumed")
        self.assertEqual(resumed[-1]["event"], "debate.completed")
        self.assertNotEqual(events[0]["run_id"], resumed[0]["run_id"])
        self.assertEqual([e["round_id"] for e in resumed if e["event"] == "round.committed"], [2])
        saved = self.request(key)["rounds"]
        self.assertEqual(saved[:1], first)
        self.assertEqual([len(r["metrics"]) for r in saved], [2, 3])

    def test_workspace_serves_only_built_files_and_preserves_api(self):
        root = self.path.parent
        dist = root / "frontend" / "dist"
        (dist / "assets").mkdir(parents=True)
        (dist / "index.html").write_text("<main>Symposion</main>")
        (dist / "assets" / "app.js").write_text("const loaded = true")
        (root / "frontend" / "private.txt").write_text("private")
        with patch("symposion.web.api.ROOT", root):
            port = self.serve("alice")
        for path, status, content in [
            ("/", 200, b"Symposion"), ("/assets/app.js", 200, b"loaded"),
            ("/docs", 200, b"swagger"), ("/api/debates", 200, b"[]"),
            ("/private.txt", 404, b"Not Found"), ("/api/unknown", 404, b"Not Found"),
        ]:
            with self.subTest(path=path), closing(HTTPConnection("127.0.0.1", port, timeout=5)) as conn:
                conn.request("GET", path)
                with conn.getresponse() as response:
                    self.assertEqual(response.status, status)
                    self.assertIn(content, response.read())

    def test_reject_unsafe_requests_before_launch(self):
        self.request(data={"name": "a", "live": True}, status=403)
        self.request(data={"name": "a", "live": "true"}, status=422)
        self.request(data={"name": "a", "directory": "/tmp"}, status=422)
        self.request(data={"name": "a"}, headers={"Origin": "https://example.org"}, status=403)
        self.request(data={"name": "a"}, headers={"Content-Type": "text/plain"}, status=415)
        self.request(headers={"Host": "example.org"}, status=400)
        self.assertEqual(self.request(), [])
