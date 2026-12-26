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

    def memories(self, name):
        with closing(sqlite3.connect(self.db)) as db:
            return db.execute("""
                SELECT m.* FROM debate_memories m JOIN debates d USING (debate_id)
                WHERE d.name = ? ORDER BY m.round_id, m.memory_id
            """, (name,)).fetchall()

    def test_restart_and_export_all_topologies(self):
        for topology in ("independent", "centralized", "hybrid", "decentralized"):
            with self.subTest(topology=topology):
                options = ["--matched-rounds"]
                if topology == "decentralized":
                    options = ["--structured-arguments", "--peer-understanding", "--dialogue-acts",
                               "--belief-revision", "--dynamic-termination"]
                self.cli("--session", topology, "--topology", topology, *options,
                         interrupt=True, status=42)
                opening = self.memories(topology)
                expected = {"independent": 0, "centralized": 2, "hybrid": 2, "decentralized": 4}
                self.assertEqual(len(opening), expected[topology])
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
                committed = self.memories(topology)
                self.assertEqual(committed[:len(opening)], opening)
                if topology == "decentralized":
                    self.assertGreater(len(committed), len(opening))
                else:
                    self.assertEqual(committed, opening)
                result = self.cli("--resume", topology, "--transcript", replay)
                self.assertIn("Saved debate replay", result.stdout)
                self.assertEqual(replay.read_bytes(), transcript.read_bytes())
                self.assertEqual(self.memories(topology), committed)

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

    def test_context_options_are_validated_stored_and_restored(self):
        for options in (("--window-size", "2"), ("--memory", "window", "--window-size", "0"),
                        ("--memory", "window", "--memory-top-k", "1"),
                        ("--memory", "recall", "--max-memory-chars", "0"),
                        ("--memory", "recall", "--memory-top-k", "-1")):
            with self.subTest(options=options):
                self.cli("--session", "invalid", *options, status=2)
        self.assertIn("No saved debates", self.cli("--list-sessions").stdout)
        self.cli("--session", "budget", "--topology", "decentralized", "--structured-arguments",
                 "--peer-understanding", "--dialogue-acts", "--belief-revision",
                 "--memory", "recall", "--memory-top-k", "1", "--max-memory-chars", "1024",
                 interrupt=True, status=42)
        for flag, value in (("--memory", "full"), ("--window-size", "2"),
                            ("--max-memory-chars", "1025"), ("--memory-top-k", "2")):
            with self.subTest(flag=flag):
                result = self.cli("--resume", "budget", flag, value, status=2)
                self.assertIn("Saved session conflicts", result.stderr)
        resumed = self.cli("--resume", "budget", "--metrics", "--trace")
        self.assertEqual(resumed.stdout.count("Memory: window(1) | completed: 2 | selected: 2-2 | omitted: 1"), 2)
        metrics = [json.loads(line) for line in resumed.stderr.splitlines() if line.startswith("{")]
        self.assertEqual(len(metrics), 6)
        for i, row in enumerate(metrics):
            context = row["context"]
            self.assertEqual(context["memory"], "recall")
            self.assertEqual(context["window_size"], 1)
            self.assertEqual(context["memory_top_k"], 1)
            self.assertEqual(context["max_memory_chars"], 1024)
            self.assertEqual(context["memory_chars"] > 0, i >= 4)
            self.assertLessEqual(context["memory_chars"], 1024)
            self.assertEqual(row["llm_calls"], 0)
        replay = self.cli("--resume", "budget", "--metrics")
        self.assertEqual([json.loads(line) for line in replay.stderr.splitlines() if line.startswith("{")],
                         metrics)

    def test_legacy_session_without_memory_options_keeps_full_history(self):
        self.cli("--session", "old", "--topology", "decentralized", "--structured-arguments",
                 interrupt=True, status=42)
        with closing(sqlite3.connect(self.db)) as db, db:
            config = json.loads(db.execute("SELECT config FROM debates").fetchone()[0])
            for key in ("memory", "window_size", "memory_top_k", "max_memory_chars"):
                config.pop(key)
            db.execute("UPDATE debates SET config = ?", (json.dumps(config),))
        self.cli("--resume", "old", "--memory", "window", status=2)
        result = self.cli("--resume", "old", "--memory", "full", "--metrics")
        self.assertNotIn('"context"', result.stderr)
        self.assertIn("Round 3 | reply", result.stdout)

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
