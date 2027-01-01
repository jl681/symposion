import json
import sqlite3
import subprocess
import sys
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from symposion.mas.persistence.storage import DebateStore
from symposion.paths import PACKAGE
from symposion.web.sessions import belief_history, inspect_memory, inspect_retrieval, inspect_shared_memory

from tests import CHECKOUT
from tests.fixtures.saved_debates import seed_debate


INTERRUPT = """
import os
import sys
sys.path.insert(0, sys.argv.pop(1))
from symposion.cli import main
from tests.fixtures.model import provider
from symposion.mas.persistence.checkpoint import RoundCheckpoint
stop_after = int(sys.argv.pop(1))
commit = RoundCheckpoint.commit
def interrupt(self, batch, *args, **kwargs):
    commit(self, batch, *args, **kwargs)
    if batch.contexts[0].round_id == stop_after:
        os._exit(42)
RoundCheckpoint.commit = interrupt
with provider():
    main()
"""


class DebateSessionCLI(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.db = Path(directory.name) / "sessions.sqlite3"

    def cli(self, *args, status=0, interrupt_after=None, live=True):
        entry = ("-c", INTERRUPT, str(CHECKOUT), str(interrupt_after or 0))
        if live and "--list-sessions" not in args:
            args = (*args, "--live")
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

    def test_default_cli_debate_resumes_in_web_worker_and_replays_in_cli(self):
        from contextlib import redirect_stdout
        from io import StringIO

        from symposion.web.sessions import prepare, snapshot
        from tests.fixtures.model import provider

        self.cli("--session", "primary", interrupt_after=1, status=42)
        store = DebateStore(self.db, "local")
        events = []
        with provider(), redirect_stdout(StringIO()):
            _, execute = prepare(store, None, store.load("primary"))
            execute(events.append)
        self.assertEqual([e.round_id for e in events if e.event == "round.committed"], [2, 3])
        transcript = self.db.with_suffix(".jsonl")
        replay = self.cli("--resume", "primary", "--transcript", transcript, live=False)
        self.assertIn("Saved debate replay (no model calls) | decentralized", replay.stdout)
        self.assertEqual(replay.stdout.count("Private revision | committed"), 4)
        rounds = snapshot(store, store.load("primary").debate_id)["rounds"]
        answers = [a for r in rounds for a in r["answers"]]
        rows = [json.loads(line) for line in transcript.read_text().splitlines()]
        self.assertEqual(len(rows), 6)
        for row, answer in zip(rows, answers, strict=True):
            message = row["message"]
            self.assertEqual(message["argument"], answer["argument"])
            question, = (n for n in message["argument"]["nodes"] if n["role"] == "question")
            expected = "user" if row["round_id"] > 1 else message["recipient_ids"][0]
            self.assertEqual(question["addressed_to"], expected)
            self.assertNotIn("user", message["recipient_ids"])
            if row["round_id"] > 1:
                self.assertEqual(question["basis"], "dialogue")
                self.assertIn(f"Question for {expected} > {question['text']}", replay.stdout)
            else:
                self.assertIn(f"question/interpretation → {expected}", replay.stdout)

    def test_restart_and_export_all_topologies(self):
        for topology in ("independent", "centralized", "hybrid", "decentralized"):
            with self.subTest(topology=topology):
                if topology == "decentralized":
                    self.cli("--session", topology, "--dynamic-termination", interrupt_after=1, status=42)
                else:
                    seed_debate(DebateStore(self.db, "local"), topology, topology,
                                matched_rounds=True, stop_after=1)
                opening = self.memories(topology)
                expected = {"independent": 0, "centralized": 2, "hybrid": 2, "decentralized": 4}
                self.assertEqual(len(opening), expected[topology])
                self.assertIn(f"{topology} | running", self.cli("--list-sessions").stdout)
                transcript = self.db.with_name(topology + ".jsonl")
                resumed = self.cli("--resume", topology, "--transcript", transcript)
                self.assertNotIn("Opening |", resumed.stdout)
                self.assertIn("Round 2 |", resumed.stdout)
                rows = [json.loads(line) for line in transcript.read_text().splitlines()]
                self.assertEqual({row["topology"] for row in rows}, {topology})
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
                result = self.cli("--resume", topology, "--transcript", replay, live=False)
                self.assertIn("Saved debate replay", result.stdout)
                self.assertEqual(replay.read_bytes(), transcript.read_bytes())
                self.assertEqual(self.memories(topology), committed)

    def test_question_status_matches_saved_prefixes_and_ignores_an_incomplete_replay_round(self):
        from contextlib import redirect_stderr, redirect_stdout
        from io import StringIO

        from symposion.cli import main
        from symposion.evaluation.termination import load_rounds
        from symposion.mas.config import DEFAULT_AGENTS
        from symposion.mas.memory.ownership import MemoryAccess
        from symposion.mas.memory.questions import question_threads
        from symposion.mas.persistence.restoration import question_snapshot
        from tests.fixtures.model import provider
        from tests.fixtures.questions import focus_question

        path = self.db.with_suffix(".jsonl")
        with provider() as client, redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            client.side_effect = lambda request: focus_question(request, follow_up=False)
            main(["debate", "--session-db", str(self.db), "--session", "questions",
                  "--live", "--transcript", str(path)])
        store = DebateStore(self.db, "local")
        debate = store.load("questions")

        def replay():
            _, _, rounds = load_rounds(path)
            for n, (messages, _) in enumerate(rounds, 1):
                access = MemoryAccess("local", debate.debate_id, DEFAULT_AGENTS, debate.topology, n + 1, messages)
                yield question_threads(access, "epictetus")

        snapshots = list(replay())
        self.assertEqual(len(snapshots), 3)
        with closing(store._connect()) as db:
            for n, threads in enumerate(snapshots, 1):
                self.assertEqual(threads, question_snapshot(db, debate, "epictetus", n))
        self.assertEqual({q.status for q in snapshots[0]}, {"unanswered"})
        self.assertEqual({q.status for q in snapshots[1]}, {"answered", "responded", "unanswered"})
        # The first participant's answer in round two is only a draft without its partner.
        path.write_text("\n".join(path.read_text().splitlines()[:3]) + "\n")
        with redirect_stderr(StringIO()):
            self.assertEqual(list(replay()), snapshots[:1])

    def test_memory_views_match_uninterrupted_debate_after_round_two_restart(self):
        store = DebateStore(self.db, "local")

        def views(name, round_id, speaker):
            args = store, store.load(name).debate_id, round_id, speaker
            return dict(shared=inspect_shared_memory(*args), private=inspect_memory(*args),
                        retrieval=inspect_retrieval(*args), evolution=belief_history(*args))

        for limit, outcome in ((2048, "included"), (100, "budget")):
            options = ("--memory", "recall", "--window-size", "1", "--max-memory-chars", str(limit))
            control, restarted = f"control-{limit}", f"restart-{limit}"
            self.cli("--session", control, *options)
            self.cli("--session", restarted, *options, interrupt_after=2, status=42)
            before = {speaker: views(restarted, 2, speaker) for speaker in ("epictetus", "epicurus")}
            self.cli("--resume", restarted)
            for speaker, prefix in before.items():
                with self.subTest(limit=limit, speaker=speaker):
                    self.assertEqual(prefix, views(control, 2, speaker))
                    self.assertEqual(views(restarted, 2, speaker), prefix)
                    self.assertFalse(prefix["retrieval"]["recall_ran"])
                    final = views(restarted, 3, speaker)
                    self.assertEqual(final, views(control, 3, speaker))
                    self.assertEqual([r["round_id"] for r in final["shared"]["records"]
                                      if r["kind"] == "agreement"], [2])
                    self.assertEqual([e["version"] for e in final["evolution"]], [1, 1, 1])
                    self.assertCountEqual([r["kind"] for r in final["private"]["records"]],
                                          ["belief", "peer_reading", "peer_reading"])
                    trace = final["retrieval"]
                    self.assertTrue(trace["recall_ran"])
                    self.assertEqual(trace["memory_chars"] > 0, outcome == "included")
                    # The same older reading ranks behind two items already in the window.
                    third, = [item for item in trace["candidates"] if item["rank"] == 3]
                    self.assertEqual((third["kind"], third["outcome"]), ("peer_reading", outcome))

    def test_conflicts_and_unknown_names(self):
        self.assertIn("No saved debates", self.cli("--list-sessions").stdout)
        self.cli("--resume", "missing", status=2)
        self.assertFalse(self.db.exists())
        self.cli("--session", "a")
        for args in (("--session", "a"), ("--resume", "a", "--topology", "hybrid"),
                     ("--resume", "a", "--session", "b"), ("--resume", "a", "--provider", "openai"),
                     ("--resume", "a", "another question"), ("--resume", "a", "--model", "other")):
            self.cli(*args, status=2)
        conflict = self.cli("--resume", "a", "--no-belief-revision", status=2)
        self.assertIn("Saved session conflicts with belief-revision", conflict.stderr)
        self.cli("--list-sessions", "--no-belief-revision", status=2)
        self.assertIn("a | completed", self.cli("--list-sessions").stdout)

    def test_context_options_are_validated_stored_and_restored(self):
        for options in (("--window-size", "2"), ("--memory", "window", "--window-size", "0"),
                        ("--memory", "window", "--memory-top-k", "1"),
                        ("--memory", "recall", "--max-memory-chars", "0"),
                        ("--memory", "recall", "--memory-top-k", "-1")):
            with self.subTest(options=options):
                self.cli("--session", "invalid", *options, status=2)
        self.assertIn("No saved debates", self.cli("--list-sessions").stdout)
        self.cli("--session", "budget",
                 "--memory", "recall", "--memory-top-k", "1", "--max-memory-chars", "1024",
                 interrupt_after=1, status=42)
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
            self.assertGreaterEqual(row["llm_calls"], 3)
        replay = self.cli("--resume", "budget", "--metrics")
        self.assertEqual([json.loads(line) for line in replay.stderr.splitlines() if line.startswith("{")],
                         metrics)

    def test_legacy_session_without_memory_options_keeps_full_history(self):
        seed_debate(DebateStore(self.db, "local"), "old", "decentralized",
                    structured_arguments=True, stop_after=1)
        with closing(sqlite3.connect(self.db)) as db, db:
            config = json.loads(db.execute("SELECT config FROM debates").fetchone()[0])
            for key in ("memory", "window_size", "memory_top_k", "max_memory_chars"):
                config.pop(key)
            db.execute("UPDATE debates SET config = ?", (json.dumps(config),))
        self.cli("--resume", "old", "--memory", "window", status=2)
        conflict = self.cli("--resume", "old", "--belief-revision", status=2)
        self.assertIn("Saved session conflicts with belief-revision", conflict.stderr)
        transcript = self.db.with_suffix(".jsonl")
        result = self.cli("--resume", "old", "--memory", "full", "--metrics", "--transcript", transcript)
        self.assertNotIn('"context"', result.stderr)
        self.assertIn("Round 3 | reply", result.stdout)
        self.assertNotIn("addressed_to", transcript.read_text())

    def test_live_continuation_requires_explicit_flag(self):
        seed_debate(DebateStore(self.db, "local"), "live", "hybrid", stop_after=1)
        result = self.cli("--resume", "live", status=2, live=False)
        self.assertIn("requires --live", result.stderr)

    def test_archived_previews_are_read_only(self):
        store = DebateStore(self.db, "local")
        seed_debate(store, "finished", "hybrid")
        seed_debate(store, "paused", "hybrid", stop_after=1)
        with closing(sqlite3.connect(self.db)) as db, db:
            db.execute("UPDATE debates SET config = json_set(config, '$.live', json('false'))")
        self.assertIn("Saved debate replay", self.cli("--resume", "finished", live=False).stdout)
        for live in (False, True):
            result = self.cli("--resume", "paused", live=live, status=2)
            self.assertIn("read-only", result.stderr)

    def test_completed_live_replay_skips_model_configuration(self):
        from contextlib import redirect_stdout
        from io import StringIO
        from unittest.mock import patch

        from symposion.cli import main
        from symposion.models.client import ModelClient
        from tests.fixtures.model import complete

        client = ModelClient("deepseek", "fixture", "test-secret")
        with patch.object(ModelClient, "configure", return_value=client) as configure, \
                patch.object(ModelClient, "complete", side_effect=complete) as calls, \
                redirect_stdout(StringIO()):
            main(["debate", "--session-db", str(self.db), "--session", "saved", "--live",
                  "--directory", str(PACKAGE / "data"), "A custom question?"])
            configure.assert_called_once()
            calls.assert_called()
            configure.reset_mock()
            calls.reset_mock()
            main(["debate", "--session-db", str(self.db), "--resume", "saved"])
            configure.assert_not_called()
            calls.assert_not_called()
        self.assertNotIn(b"test-secret", self.db.read_bytes())
