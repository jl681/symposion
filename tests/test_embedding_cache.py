import sqlite3
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock

from symposion.agent.actions import Answer, RecallMemory
from symposion.agent.dialogue import Turn
from symposion.agent.embedding_cache import CachedEncoder
from symposion.agent.semantic_retrieval import retrieve_memories
from symposion.agent.storage import SessionStore
from symposion.agent.structured_memory import Commitment, Memory, MemoryKind


class EmbeddingCacheTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "session.sqlite3"
        self.store = SessionStore(self.path, "a")
        self.add(self.store, ["自由", "幸福"])
        self.encode = Mock(side_effect=lambda q, texts: [
            [3, 4] if t == "自由" else [4, -3] for t in [q, *texts]])

    def add(self, store, quotes):
        key = store.append(Turn(" ".join(quotes), Answer("?", "I", "A", ("p1",))))
        store.save_memories(key, [Memory(key, MemoryKind.CLAIM, text, "user",
                                         Commitment.ENDORSED, "question") for text in quotes])

    def search(self, query="自由", key="model@1", session="a"):
        with closing(sqlite3.connect(self.path)) as db:
            cache = CachedEncoder(db, session, key, self.encode)
            return retrieve_memories(query, cache.memories, cache)

    def test_filtered_cache_keeps_memory_ids_aligned(self):
        intent = RecallMemory("幸福", "user", required_term="幸福")
        with closing(sqlite3.connect(self.path)) as db:
            cache = CachedEncoder(db, "a", "model@1", self.encode, intent=intent)
            hits = retrieve_memories("幸福", cache.memories, cache, intent=intent)
            self.assertEqual([h.memory.quote for h in hits], ["幸福"])
            self.encode.assert_called_once_with("幸福", ["幸福"])
        self.assertEqual(self.search()[0].memory.quote, "自由")
        self.encode.assert_called_with("自由", ["自由"])

    def test_cold_warm_and_incremental(self):
        first = self.search()
        self.encode.assert_called_with("自由", ["自由", "幸福"])
        self.assertEqual(self.search(), first)
        self.encode.assert_called_with("自由", [])
        self.assertEqual(self.search("幸福")[0].memory.quote, "幸福")
        self.add(self.store, ["正义"])
        self.search()
        self.encode.assert_called_with("自由", ["正义"])

    def test_new_revision_and_edited_quote(self):
        self.search()
        self.search(key="model@2")
        self.encode.assert_called_with("自由", ["自由", "幸福"])
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("UPDATE memories SET quote = '选择' WHERE quote = '自由'")
        self.search()
        self.encode.assert_called_with("自由", ["选择"])

    def test_isolation_and_reset(self):
        other = SessionStore(self.path, "b")
        self.add(other, ["自由"])
        self.search()
        self.search(session="b")
        self.encode.assert_called_with("自由", ["自由"])
        self.store.clear()
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM memory_embeddings").fetchone(), (1,))
        self.search(session="b")
        self.encode.assert_called_with("自由", [])

    def test_invalid_batch_never_saved(self):
        self.encode.side_effect = None
        self.encode.return_value = [[1, 0], [0, 1], [1]]
        with self.assertRaises(ValueError):
            self.search()
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM memory_embeddings").fetchone(), (0,))

    def test_concurrent_reset(self):
        def reset(query, quotes):
            self.store.clear()
            return [[1], [1], [1]]
        self.encode.side_effect = reset
        with self.assertRaisesRegex(RuntimeError, "changed"):
            self.search()
