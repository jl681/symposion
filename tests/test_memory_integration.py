import sqlite3
import unittest
from contextlib import closing, redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from symposion.agent.session import Session
from symposion.agent.storage import SCHEMA, SessionStore
from symposion.agent.structured_memory import Commitment, MemoryKind
from symposion.cli import main
from symposion.knowledge.corpus import Corpus
from tests.test_chat import replies
from tests.test_llm_policy import response


class MemoryIntegrationTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "chat.sqlite3"
        self.corpus = Corpus()
        self.client = Mock(model="fixture")
        self.question = "我认为自由意味着不受任意干涉。"
        self.item = dict(kind="definition", quote=self.question, subject="user",
                         commitment="endorsed", source_field="question")
        self.calls = replies(self.corpus.search("opinion")[0].id)
        self.extraction = response("record_memories", memories=[self.item])
        self.client.complete.side_effect = self.calls + [self.extraction]
        output = redirect_stdout(StringIO())
        output.__enter__()
        self.addCleanup(output.__exit__, None, None, None)

    def session(self, name="freedom", enabled=True):
        return Session(store=SessionStore(self.path, name), structured_memory=enabled)

    def ask(self, session):
        return session.ask(self.question, self.corpus, self.client)

    def test_upgrade_and_restore_by_database_id_without_backfill(self):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute(SCHEMA)
            db.execute("""INSERT INTO turns VALUES
                       (12, 'freedom', 'Old', 'Q', 'I', 'A', '["p1"]')""")
        session = self.session()
        self.assertEqual(session.turns[0].question, "Old")
        self.assertFalse(session.memories)
        self.ask(session)
        self.assertEqual(self.client.complete.call_count, 4)
        restored = self.session(enabled=False)
        memory, = restored.memories
        self.assertEqual(memory.turn_id, 13)
        self.assertEqual(memory.quote, self.question)
        self.assertIs(memory.kind, MemoryKind.DEFINITION)
        self.assertIs(memory.commitment, Commitment.ENDORSED)
        self.assertEqual(restored.turns, session.turns)

    def test_isolation_idempotence_and_cascade(self):
        first = self.session()
        self.ask(first)
        memory, = first.memories
        first.store.save_memories(memory.turn_id, [memory])
        self.assertEqual(first.memories, [memory])
        second = self.session("other")
        self.assertFalse(second.memories)
        with self.assertRaises(ValueError):
            second.store.save_memories(memory.turn_id, [memory])
        self.client.complete.side_effect = self.calls + [self.extraction]
        self.ask(second)
        first.reset()
        with self.assertRaises(ValueError):
            first.store.save_memories(memory.turn_id, [memory])
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM memories").fetchone(), (1,))
        self.assertEqual(len(second.memories), 1)

    def test_invalid_and_duplicate_siblings_do_not_hide_valid_candidate(self):
        batch = response("record_memories", memories=[
            dict(self.item, quote="Invented"), self.item, self.item])
        self.client.complete.side_effect = self.calls + [batch]
        session = Session(structured_memory=True)
        with redirect_stderr(StringIO()) as errors:
            self.ask(session)
        self.assertIn("Rejected memory 1", errors.getvalue())
        self.assertEqual(len(session.memories), 1)
        session.reset()
        self.assertFalse(session.memories)

    def test_extraction_failure_preserves_turn_and_answer(self):
        for name, failure in [("offline", OSError("offline")), ("malformed", {})]:
            self.client.complete.side_effect = self.calls + [failure]
            with redirect_stderr(StringIO()) as errors:
                answer = self.ask(self.session(name))
            self.assertIn("Memory update failed", errors.getvalue())
            restored = self.session(name)
            self.assertEqual(restored.turns[0].answer, answer)
            self.assertFalse(restored.memories)

    def test_memory_write_failure_preserves_turn(self):
        session = self.session()
        with patch.object(session.store, "save_memories", side_effect=sqlite3.OperationalError), \
                redirect_stderr(StringIO()) as errors:
            answer = self.ask(session)
        self.assertIn("Memory update failed", errors.getvalue())
        self.assertEqual(self.session().turns[0].answer, answer)
        self.assertFalse(session.memories)

    def test_failed_turn_commit_skips_extraction(self):
        session = self.session()
        with patch.object(session.store, "append", side_effect=sqlite3.OperationalError), \
                self.assertRaises(sqlite3.OperationalError):
            self.ask(session)
        self.assertEqual(self.client.complete.call_count, 3)
        self.assertFalse(session.turns or session.memories)

    def test_empty_extraction_and_disabled_mode(self):
        self.client.complete.side_effect = self.calls + [response("record_memories", memories=[])] + self.calls
        with redirect_stderr(StringIO()) as errors:
            self.ask(self.session())
            self.ask(self.session(enabled=False))
        self.assertFalse(errors.getvalue())
        self.assertEqual(self.client.complete.call_count, 7)
        self.assertFalse(self.session().memories)

    def test_cli_memory_reopens_without_extraction(self):
        def chat(inputs, *options):
            with patch("symposion.agent.chat.SESSION_DB", self.path), \
                    patch("symposion.agent.chat.setup", return_value=(self.client, self.corpus)), \
                    patch("builtins.input", side_effect=[*inputs, "/exit"]), \
                    redirect_stdout(StringIO()) as log:
                main(["chat", "--live", "--session", "freedom", *options])
            return log.getvalue()

        chat([self.question], "--structured-memory")
        log = chat(["/memory", "/reset", "yes", "/memory"])
        self.assertIn("definition | user | endorsed | " + self.question, log)
        self.assertIn("Structured memories: 0", log)
        self.assertEqual(self.client.complete.call_count, 4)
