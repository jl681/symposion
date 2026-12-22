import unittest
from dataclasses import replace
from unittest.mock import Mock

from symposion.agent.actions import RecallMemory
from symposion.agent.semantic_retrieval import retrieve_memories
from symposion.evaluation.memory_dataset import load_pilot


class DialogueRetrievalTests(unittest.TestCase):
    def setUp(self):
        self.pilot = load_pilot()
        self.old, self.new = self.pilot.memories[0], self.pilot.memories[7]
        self.assistant = self.pilot.memories[6]

    def test_changes_use_distinct_turns_and_original_question(self):
        repeated = replace(self.new, quote="I now accept an exception")
        topic = self.pilot.memories[1]
        encode = Mock(return_value=[[1, 0], [.95, .3], [.9, .4], [.93, -.36], [.8, .6]])
        question = "我现在如何看待限制言论？我的观点是否发生过变化？"
        hits = retrieve_memories(question, [self.assistant, repeated, self.new, topic, self.old],
                                 encode, top_k=2, intent=RecallMemory("言论", "user", "evolution"))
        self.assertEqual([h.memory.turn_id for h in hits], [1, 8])
        self.assertEqual(encode.call_count, 1)
        self.assertIn(question, encode.call_args.args[0])

    def test_no_assistant_fallback_for_explicit_personal_view(self):
        encode = Mock()
        hits = retrieve_memories("my view", [self.assistant], encode,
                                 intent=RecallMemory("my view", "user"))
        encode.assert_not_called()
        self.assertEqual(hits, [])

    def test_general_question_retains_assistant_and_removes_exact_duplicates(self):
        candidates = [self.assistant, replace(self.assistant, turn_id=2), self.new]
        hits = retrieve_memories("definition", candidates, lambda *_: [[1]] * 4,
                                 intent=RecallMemory("谁定义了宽容？"), top_k=2)
        self.assertEqual([h.memory for h in hits], [self.assistant, self.new])

    def test_baseline_keeps_original_query_and_ranking(self):
        encode = Mock(return_value=[[1], [1], [1]])
        hits = retrieve_memories("my view", [self.assistant, self.new], encode, top_k=1)
        self.assertEqual(hits[0].memory, self.assistant)
        self.assertEqual(encode.call_args.args[0], "my view")

    def test_combined_time_expressions_filter_mill_before_top_k(self):
        old = replace(self.old, turn_id=1)
        new = replace(self.new, turn_id=10)
        mill = replace(self.assistant, turn_id=10, subject="mill")
        for times in ("最初和现在", "过去与目前", "以前、现在"):
            with self.subTest(times=times):
                hits = retrieve_memories(
                    f"我{times}对于政府干预个人自由的观点分别是什么？",
                    [new, mill, old], lambda *_: [[1], [1], [1]],
                    top_k=2, intent=RecallMemory("政府干预个人自由", "user", "evolution"))
                self.assertEqual([h.memory for h in hits], [old, new])

    def test_specific_topic_can_return_no_evidence(self):
        question = "3. 我之前对于遗产税率有什么具体主张？"
        tax = replace(self.old, quote="我主张对遗产税设置免征额。")
        for candidates in ([self.old, self.new], [self.old, self.new, tax]):
            hits = retrieve_memories(question, candidates,
                                     lambda q, texts: [[1]] * (len(texts) + 1),
                                     top_k=2, intent=RecallMemory("遗产税率", "user", required_term="遗产税"))
            self.assertEqual([h.memory for h in hits], [tax] if tax in candidates else [])

    def test_temporal_order_with_one_slot(self):
        for timing, expected in (("latest", self.new), ("earliest", self.old)):
            with self.subTest(timing=timing):
                hits = retrieve_memories("topic", [self.old, self.new], lambda *_: [[1]] * 3,
                                         top_k=1, intent=RecallMemory("topic", "user", timing))
                self.assertEqual(hits[0].memory, expected)

    def test_kind_and_source_filter_before_encoding(self):
        from symposion.agent.structured_memory import MemoryKind
        definition = replace(self.old, kind=MemoryKind.DEFINITION)
        encode = Mock(return_value=[[1], [1]])
        retrieve_memories("topic", [definition, replace(definition, source_field="application"),
                                    replace(definition, kind=MemoryKind.CLAIM)], encode,
                          intent=RecallMemory("topic", "user", kind="definition"))
        encode.assert_called_once_with("topic", [definition.quote])
