import json
from contextlib import closing
from http.client import HTTPConnection
from unittest.mock import patch

from tests.fixtures.live_api import LiveAPITestCase


class WorkspaceTests(LiveAPITestCase):
    def test_browser_options_match_model_launch(self):
        with closing(HTTPConnection("127.0.0.1", self.port, timeout=5)) as conn:
            conn.request("GET", "/api/workspace")
            response = conn.getresponse()
            self.assertEqual(response.status, 200)
            options = json.load(response)
        self.assertEqual(set(options), {"allow_live", "allow_diagnostics", "agents", "question", "providers",
                                        "defaults"})
        self.assertEqual(options["defaults"], dict(topology="decentralized", belief_revision=True,
                                                   dynamic_termination=False, memory="full"))
        self.assertTrue(options["allow_live"])
        self.assertFalse(options["allow_diagnostics"])
        self.assertIn("deepseek", options["providers"])
        key = self.start(name="Browser", agents=options["agents"][:2])
        self.assertEqual(self.events(key)[-1]["event"], "debate.completed")
        saved = self.request(key)
        self.assertEqual(saved["topology"], options["defaults"]["topology"])
        self.assertTrue(saved["tracks_beliefs"])
        self.assertEqual([r["stage"] for r in saved["rounds"]], ["opening", "response", "response"])
        self.assertEqual(saved["question"], options["question"])
        self.assertEqual(saved["provider"], "deepseek")
        self.assertEqual(saved["model"], self.request()[0]["model"])
        self.assertEqual(saved["memory"], "full")

    def test_new_debates_offer_no_topology_override(self):
        with closing(HTTPConnection("127.0.0.1", self.port, timeout=5)) as conn:
            conn.request("GET", "/openapi.json")
            schema = json.load(conn.getresponse())
        self.assertNotIn("topology", schema["components"]["schemas"]["NewDebate"]["properties"])
        for topology in ("independent", "centralized", "hybrid", "decentralized", None):
            with self.subTest(topology=topology):
                self.request(data=dict(live=True, name="unsupported", topology=topology), status=422)
        self.calls.assert_not_called()
        self.assertEqual(self.request(), [])

    def test_session_memory_mode_is_visible_without_private_settings(self):
        from symposion.web.sessions import summary
        from symposion.mas.persistence.storage import DebateStore
        from dataclasses import replace

        info = self.request(data=dict(live=True, name="Recent", memory="window", window_size=2), status=202)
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
        from symposion.mas.persistence.storage import DebateStore

        for options in (dict(memory="window", max_memory_chars=10), dict(window_size=1),
                        dict(memory="recall", window_size=True), dict(memory="recall", memory_top_k=0)):
            self.request(data=dict(live=True, name="invalid", **options), status=422)
        self.assertEqual(self.request(), [])
        key = self.start(name="recall", memory="recall", memory_top_k=1)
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

    def test_invalid_debate_settings_fail_before_launch_or_resume(self):
        from symposion.mas.persistence.storage import DebateStore

        for options in (dict(dialogue_acts=False, belief_revision=True),
                        dict(matched_rounds=True, dynamic_termination=True)):
            self.request(data=dict(live=True, name="bad", **options), status=422)
        self.assertEqual(self.request(), [])
        key = self.resume_saved("hybrid")
        self.assertEqual(self.events(key)[-1]["event"], "debate.completed")
        store = DebateStore(self.path, "alice")
        original = store.load("hybrid")
        broken = store.create("broken", original.question, original.topology, original.participants,
                              config=dict(original.config, belief_revision=True))
        archived = store.create("archived", original.question, original.topology, original.participants,
                                config=dict(original.config, live=False))
        with patch("symposion.web.sessions.ModelClient.configure") as configure:
            self.request("/" + archived.debate_id + "/resume", {"live": True}, status=409)
            self.request("/" + archived.debate_id + "/resume", {}, status=422)
            self.request("/" + broken.debate_id + "/resume", {"live": True}, status=409)
        configure.assert_not_called()

    def test_reject_unsafe_requests_before_launch(self):
        readonly = self.serve("alice", allow_live=False)
        self.request(data={"name": "a", "live": True}, port=readonly, status=403)
        for data in ({"name": "a"}, {"name": "a", "live": False}, {"name": "a", "live": 1}):
            self.request(data=data, status=422)
        self.calls.assert_not_called()
        self.request(data={"name": "a", "live": "true"}, status=422)
        self.request(data={"name": "a", "directory": "/tmp"}, status=422)
        self.request(data={"name": "a"}, headers={"Origin": "https://example.org"}, status=403)
        self.request(data={"name": "a"}, headers={"Content-Type": "text/plain"}, status=415)
        self.request(headers={"Host": "example.org"}, status=400)
        self.assertEqual(self.request(), [])
