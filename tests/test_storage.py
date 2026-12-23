import json
import sqlite3
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from symposion.agent.session import Session
from symposion.memory.storage import SessionStore
from symposion.cli import main
from symposion.knowledge.corpus import Corpus
from tests.fixtures.responses import replies


class StorageTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "nested" / "chat.sqlite3"
        self.corpus = Corpus()
        self.client = Mock(model="fixture")
        self.client.complete.side_effect = replies(self.corpus.search("opinion")[0].id) * 6
        output = redirect_stdout(StringIO())
        output.__enter__()
        self.addCleanup(output.__exit__, None, None, None)

    def reopen(self, name="Mill's 自由", size=None):
        return Session(store=SessionStore(self.path, name), window_size=size)

    def test_restore_complete_turns_then_select_window(self):
        first = self.reopen()
        first.ask("自由？", self.corpus, self.client)
        first.ask("Why?", self.corpus, self.client)
        restored = self.reopen(size=1)
        self.assertEqual(first.turns, restored.turns)
        restored.ask("How?", self.corpus, self.client)
        messages = self.client.complete.call_args_list[-3].args[0]["messages"]
        self.assertEqual(len(messages), 4)
        self.assertEqual(messages[1]["content"], "Why?")
        self.assertEqual(json.loads(messages[-1]["content"])["observations"], [])
        self.assertEqual(len(self.reopen().turns), 3)

    def test_isolated_reset(self):
        first = self.reopen()
        first.ask("A", self.corpus, self.client)
        self.reopen("other").ask("B", self.corpus, self.client)
        first.reset()
        self.assertFalse(first.turns or self.reopen().turns)
        self.assertEqual(self.reopen("other").turns[0].question, "B")

    def test_stale_writer_cannot_append_or_reset(self):
        stale = self.reopen()
        self.reopen().ask("A", self.corpus, self.client)
        with self.assertRaisesRegex(RuntimeError, "changed elsewhere"):
            stale.ask("B", self.corpus, self.client)
        with self.assertRaises(RuntimeError):
            stale.reset()
        self.assertFalse(stale.turns)
        self.assertEqual(len(self.reopen().turns), 1)

    def test_failed_model_and_failed_write_leave_no_turns(self):
        session = self.reopen()
        with patch.object(session.store, "append", side_effect=sqlite3.OperationalError):
            with self.assertRaises(sqlite3.Error):
                session.ask("A", self.corpus, self.client)
        self.client.complete.side_effect = OSError("offline")
        with self.assertRaises(OSError):
            session.ask("B", self.corpus, self.client)
        self.assertFalse(session.turns or self.reopen().turns)

    def test_cli_resume_and_confirm_reset(self):
        def chat(*inputs):
            with patch("symposion.agent.chat.SESSION_DB", self.path), \
                    patch("symposion.agent.chat.setup", return_value=(self.client, self.corpus)), \
                    patch("builtins.input", side_effect=[*inputs, "/exit"]), \
                    redirect_stdout(StringIO()) as log:
                main(["chat", "--live", "--session", "freedom"])
            return log.getvalue()

        chat("Test question")
        self.assertIn("You > Test question", chat("/reset", "no", "/history"))
        self.assertIn("History cleared", chat("/reset", "yes"))
        self.assertIn("Completed turns: 0", chat("/history"))

    def test_no_scripted_or_blank_session(self):
        with self.assertRaises(ValueError):
            self.reopen(" ")
        with redirect_stderr(StringIO()), self.assertRaises(SystemExit):
            main(["chat", "--session", "test"])
