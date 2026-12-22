import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from symposion.agent.actions import Answer
from symposion.agent.session import Session
from symposion.agent.turn import Turn
from symposion.agent.storage import SessionStore
from symposion.agent.structured_memory import Commitment, Memory, MemoryKind
from symposion.cli import main
from symposion.knowledge.corpus import Corpus
from tests.test_chat import replies
from tests.test_llm_policy import response


class ContextInjectionTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "test.sqlite3"
        self.corpus = Corpus()
        self.key, self.old = [hit.id for hit in self.corpus.search("opinion")]
        self.client = Mock(model="demo")
        self.client.prepare.side_effect = lambda request: request
        self.client.complete.side_effect = replies(self.key) * 3
        self.encoder = Mock(cache_key="fixture-v1")
        self.encoder.side_effect = lambda q, texts: [[1, 0]] + [
            [1, 0] if text == "我的自由定义" else [0, 1] for text in texts]
        self.log = StringIO()
        for manager in [redirect_stdout(self.log), redirect_stderr(self.log),
                        patch("symposion.agent.session.MultilingualE5", return_value=self.encoder)]:
            manager.__enter__()
            self.addCleanup(manager.__exit__, None, None, None)

    def add(self, store, text):
        key = store.append(Turn(text, Answer("?", "I", "A", (self.old,))))
        store.save_memories(key, [Memory(key, MemoryKind.DEFINITION, text, "user",
                                         Commitment.ENDORSED, "question")])

    def seed(self):
        store = SessionStore(self.path, "one")
        self.add(store, "幸福")
        self.add(SessionStore(self.path, "other"), "private")
        self.add(store, "我的自由定义")
        self.add(store, "recent")
        return store

    def contexts(self):
        return [json.loads(call.args[0]["messages"][-1]["content"])
                for call in self.client.complete.call_args_list]

    def test_cli_retrieves_once_and_injects_into_every_step(self):
        self.seed()
        with patch("symposion.agent.chat.SESSION_DB", self.path), \
                patch("symposion.agent.chat.setup", return_value=(self.client, self.corpus)), \
                patch("builtins.input", side_effect=["自由？", "/exit"]):
            main(["chat", "--session", "one", "--live", "--memory", "window",
                  "--window-size", "1", "--recall", "1", "--trace"])
        self.encoder.assert_called_once_with("自由？", ["幸福", "我的自由定义"])
        contexts = self.contexts()
        self.assertEqual([c["steps_left"] for c in contexts], [6, 5, 4])
        self.assertEqual([len(c["observations"]) for c in contexts], [0, 0, 1])
        for context in contexts:
            memory, = context["retrieved_memories"]
            self.assertEqual(memory, dict(turn_id=3, speaker="user", subject="user",
                                           kind="definition", commitment="endorsed",
                                           quote="我的自由定义", source_field="question"))
        request = self.client.complete.call_args.args[0]
        self.assertEqual(request["messages"][1]["content"], "recent")
        self.assertNotIn("我的自由定义", request["messages"][0]["content"])
        schema = request["tools"][-1]["function"]["parameters"]["properties"]
        self.assertEqual(schema["citations"]["items"]["enum"], [self.key])
        self.assertIn("2 eligible | 1 selected", self.log.getvalue())
        self.assertIn("Turn ID 3", self.log.getvalue())

    def test_restored_cache_and_reset(self):
        self.seed()
        for _ in range(2):
            session = Session(store=SessionStore(self.path, "one"), window_size=1, recall=2)
            session.ask("Q", self.corpus, self.client, trace=True)
        self.encoder.assert_called_with("Q", ["recent"])
        self.assertIn("Cache hits: 2 | New vectors: 1", self.log.getvalue())
        session.reset()
        session.ask("new", self.corpus, self.client)
        self.assertNotIn("retrieved_memories", self.contexts()[-1])
        self.assertEqual(self.encoder.call_count, 2)

    def test_disabled_or_no_omitted_turns(self):
        store = self.seed()
        for session in (Session(store=store, window_size=1), Session(store=store, recall=1)):
            session.ask("Q", self.corpus, self.client)
        self.encoder.assert_not_called()
        self.assertTrue(all("retrieved_memories" not in c for c in self.contexts()))

    def test_in_memory_extraction_then_recall(self):
        item = dict(kind="claim", quote="first", source_field="question",
                    subject="user", commitment="endorsed")
        self.client.complete.side_effect = (
            replies(self.key) + [response("record_memories", memories=[item])]
            + (replies(self.key) + [response("record_memories", memories=[])]) * 2)
        session = Session(window_size=1, structured_memory=True, recall=1)
        for q in ("first", "second", "third"):
            session.ask(q, self.corpus, self.client)
        self.encoder.assert_called_once_with("third", ["first"])
        self.assertEqual(self.contexts()[-2]["retrieved_memories"][0]["quote"], "first")
        self.assertNotIn("retrieved_memories", self.contexts()[-1])

    def test_recall_failure_falls_back_to_recent_history(self):
        session = Session(store=self.seed(), window_size=1, recall=1)
        self.encoder.side_effect = RuntimeError("unavailable")
        session.ask("Q", self.corpus, self.client)
        self.assertIn("Recall failed", self.log.getvalue())
        self.assertNotIn("retrieved_memories", self.contexts()[0])
        self.assertEqual(len(session.turns), 4)

    def test_old_citation_still_rejected(self):
        session = Session(store=self.seed(), window_size=1, recall=2)
        self.client.complete.side_effect = [replies(self.old)[-1]]
        with self.assertRaisesRegex(ValueError, "Unread citation"):
            session.ask("Q", self.corpus, self.client)
        self.assertEqual(len(session.turns), 3)
