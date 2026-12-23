import json
import sqlite3
import subprocess
import sys
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from symposion.paths import PACKAGE


INTERRUPT = """
import os
from symposion.cli import main
from symposion.mas.checkpoint import RoundCheckpoint
commit = RoundCheckpoint.commit
def interrupt(self, *args, **kwargs):
    commit(self, *args, **kwargs)
    os._exit(42)
RoundCheckpoint.commit = interrupt
main()
"""


class DebateSessionCLI(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.db = Path(directory.name) / "sessions.sqlite3"

    def cli(self, *args, status=0, interrupt=False):
        entry = ("-c", INTERRUPT) if interrupt else ("-m", "symposion")
        result = subprocess.run(
            [sys.executable, "-B", "-S", *entry, "debate", "--session-db", self.db, *args],
            cwd=PACKAGE.parent, text=True, capture_output=True, timeout=15)
        self.assertEqual(result.returncode, status, result.stderr)
        return result

    def test_restart_and_export_all_topologies(self):
        for topology in ("independent", "centralized", "hybrid", "decentralized"):
            with self.subTest(topology=topology):
                options = ["--matched-rounds"]
                if topology == "decentralized":
                    options = ["--structured-arguments", "--peer-understanding", "--dialogue-acts",
                               "--belief-revision", "--dynamic-termination"]
                self.cli("--session", topology, "--topology", topology, *options,
                         interrupt=True, status=42)
                self.assertIn(f"{topology} | running", self.cli("--list-sessions").stdout)
                transcript = self.db.with_name(topology + ".jsonl")
                resumed = self.cli("--resume", topology, "--transcript", transcript)
                self.assertNotIn("Opening |", resumed.stdout)
                self.assertIn("Round 2 |", resumed.stdout)
                rows = [json.loads(line) for line in transcript.read_text().splitlines()]
                self.assertEqual(sum(row.get("round_id") == 1 for row in rows), 2)
                if topology == "decentralized":
                    self.assertIn("Private revision |", resumed.stdout)
                    self.assertIn("Debate stopped |", resumed.stdout)
                replay = transcript.with_suffix(".replay")
                result = self.cli("--resume", topology, "--transcript", replay)
                self.assertIn("Saved debate replay", result.stdout)
                self.assertEqual(replay.read_bytes(), transcript.read_bytes())

    def test_conflicts_and_unknown_names(self):
        self.assertIn("No saved debates", self.cli("--list-sessions").stdout)
        self.cli("--resume", "missing", status=2)
        self.assertFalse(self.db.exists())
        self.cli("--session", "a")
        for args in (("--session", "a"), ("--resume", "a", "--topology", "hybrid"),
                     ("--resume", "a", "--session", "b"), ("--resume", "a", "--live"),
                     ("--resume", "a", "another question"), ("--resume", "a", "--model", "other")):
            self.cli(*args, status=2)
        self.assertIn("a | completed", self.cli("--list-sessions").stdout)

    def test_live_continuation_requires_explicit_flag(self):
        self.cli("--session", "live", "--topology", "hybrid", interrupt=True, status=42)
        with closing(sqlite3.connect(self.db)) as db, db:
            config = json.loads(db.execute("SELECT config FROM debates").fetchone()[0])
            config["live"] = True
            db.execute("UPDATE debates SET config = ?", (json.dumps(config),))
        result = self.cli("--resume", "live", status=2)
        self.assertIn("requires --live", result.stderr)

    def test_completed_live_replay_skips_model_configuration(self):
        from contextlib import redirect_stdout
        from io import StringIO
        from unittest.mock import patch

        from symposion.cli import main
        from symposion.knowledge.corpus import Corpus
        from symposion.models.client import ModelClient
        from tests.fixtures.debates import opening

        calls = []
        for agent in ("epictetus", "epicurus"):
            calls.extend(opening(Corpus(PACKAGE / "data" / agent).search("pain")[0].id, 1))
        client = ModelClient("deepseek", "fixture", "test-secret")
        with patch.object(ModelClient, "configure", return_value=client) as configure, \
                patch.object(ModelClient, "complete", side_effect=calls) as complete, \
                redirect_stdout(StringIO()):
            main(["debate", "--session-db", str(self.db), "--session", "saved", "--live",
                  "--directory", str(PACKAGE / "data"), "A custom question?"])
            main(["debate", "--session-db", str(self.db), "--resume", "saved"])
            configure.assert_called_once()
            self.assertEqual(complete.call_count, len(calls))
        self.assertNotIn(b"test-secret", self.db.read_bytes())
