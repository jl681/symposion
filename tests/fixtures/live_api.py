"""Run the workspace API on a temporary loopback port with a local model fixture."""

import json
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


@unittest.skipUnless(find_spec("fastapi") and find_spec("uvicorn"), "Install the ui extra")
class LiveAPITestCase(unittest.TestCase):
    def setUp(self):
        from tests.fixtures.model import provider
        local = provider()
        self.calls = local.__enter__()
        self.addCleanup(local.__exit__, None, None, None)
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
        options.setdefault("allow_live", True)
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
        info = self.request(data=dict(live=True, **options), status=202)
        return "/" + info["debate_id"]

    def resume_saved(self, topology, **options):
        """Continue a historical session interrupted before its first round committed."""
        from symposion.mas.persistence.storage import DebateStore
        from tests.fixtures.saved_debates import seed_debate

        saved = seed_debate(DebateStore(self.path, "alice"), topology, topology, stop_after=0, **options)
        key = "/" + saved.debate_id
        info = self.request(key + "/resume", {"live": True}, status=202)
        self.assertEqual(info["topology"], topology)
        return key
