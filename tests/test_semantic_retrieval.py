import sqlite3
import sys
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from symposion.agent.actions import Answer
from symposion.agent.dialogue import Turn
from symposion.agent.semantic_retrieval import retrieve_memories
from symposion.agent.storage import SessionStore, read_memories
from symposion.agent.structured_memory import Memory, MemoryKind, Commitment
from symposion.models.embeddings import MultilingualE5


class SemanticRetrievalTests(unittest.TestCase):
    def setUp(self):
        self.memories = [Memory(i, MemoryKind.CLAIM, quote, "user", Commitment.ENDORSED, "question")
                         for i, quote in enumerate(["幸福", "个人选择", "平等"], 1)]

    def test_one_batch_cosine_and_source(self):
        encoder = Mock(return_value=[[3, 4], [-3, -4], [6, 8], [4, -3]])
        hits = retrieve_memories("自由", self.memories, encoder, top_k=2)
        encoder.assert_called_once_with("自由", ["幸福", "个人选择", "平等"])
        self.assertEqual([hit.memory.turn_id for hit in hits], [2, 3])
        self.assertAlmostEqual(hits[0].score, 1)
        self.assertAlmostEqual(hits[1].score, 0)
        self.assertIs(hits[0].memory, self.memories[1])

    def test_ties_are_stable_and_negative_scores_preserved(self):
        hits = retrieve_memories("Q", self.memories, lambda *_: [[1], [-1], [-2], [-3]], top_k=5)
        self.assertEqual([hit.memory for hit in hits], self.memories)
        self.assertEqual([hit.score for hit in hits], [-1] * 3)

    def test_empty_and_invalid_inputs_do_not_call_encoder(self):
        encoder = Mock()
        self.assertEqual(retrieve_memories("Q", [], encoder), [])
        for question, k in [(" ", 1), ("Q", 0), ("Q", True)]:
            with self.assertRaises(ValueError):
                retrieve_memories(question, self.memories, encoder, top_k=k)
        encoder.assert_not_called()

    def test_invalid_embeddings(self):
        for vectors in [[[1]], [[1], [1, 2]], [[0], [1]], [[1], [float("nan")]],
                        [[1], [float("inf")]], [[], []]]:
            with self.subTest(vectors=vectors), self.assertRaises(ValueError):
                retrieve_memories("Q", self.memories[:1], lambda *_: vectors)

    def test_e5_prefixes(self):
        module = Mock()
        encode = module.SentenceTransformer.return_value.encode
        encode.return_value.tolist.return_value = [[1], [2]]
        with patch.dict(sys.modules, sentence_transformers=module):
            self.assertEqual(MultilingualE5()("自由", ["选择"]), [[1], [2]])
        encode.assert_called_once_with(["query: 自由", "passage: 选择"], show_progress_bar=False)

    def test_cache_key_matches_explicit_revision_without_private_config(self):
        module = Mock()
        module.SentenceTransformer.return_value = object()
        with patch.dict(sys.modules, sentence_transformers=module):
            encoder = MultilingualE5()
            module.SentenceTransformer.assert_not_called()
            self.assertIs(encoder.model, encoder.model)
        module.SentenceTransformer.assert_called_once()
        args, kwargs = module.SentenceTransformer.call_args
        self.assertTrue(kwargs["local_files_only"])
        self.assertRegex(kwargs["revision"], r"^[0-9a-f]{40}$")
        self.assertEqual(encoder.cache_key, f"{args[0]}@{kwargs['revision']}:passage-v1")

    def test_cold_cache_downloads_pinned_revision(self):
        module = Mock()
        model = object()
        module.SentenceTransformer.side_effect = [FileNotFoundError(), model]
        with patch.dict(sys.modules, sentence_transformers=module):
            encoder = MultilingualE5()
            self.assertIs(encoder.model, model)
        self.assertEqual(module.SentenceTransformer.call_count, 2)
        module.SentenceTransformer.assert_called_with(encoder.MODEL_ID, revision=encoder.REVISION)

    def test_read_only_session_selection(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "test.sqlite3"
            for name, memory in zip(["one", "two"], self.memories):
                store = SessionStore(path, name)
                turn_id = store.append(Turn(memory.quote, Answer("?", "I", "A", ("p1",))))
                store.save_memories(turn_id, [memory])
            with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
                self.assertEqual(read_memories(db, "two"), [self.memories[1]])
