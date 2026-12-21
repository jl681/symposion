import json
import unittest
from dataclasses import asdict, fields
from unittest.mock import Mock

from symposion.agent.actions import Answer
from symposion.agent.dialogue import Turn
from symposion.agent.memory_extractor import (
    build_extraction_request, extract_memories, parse_candidates,
)
from symposion.agent.structured_memory import MemoryCandidate, validate_memory
from symposion.models.client import ModelClient
from tests.test_llm_policy import response


class MemoryExtractorTests(unittest.TestCase):
    def setUp(self):
        self.turn = Turn("假设自由意味着不受干涉。", Answer(
            "谁能干涉？", "密尔讨论了干涉的边界。", "考虑噪声问题。", ("p1",)))
        self.item = dict(kind="definition", quote=self.turn.question, subject="user",
                         commitment="hypothetical", source_field="question")

    def test_request_contains_only_one_turn_and_no_decision_tools(self):
        client = ModelClient("deepseek", "demo", "private-test-key")
        request = client.prepare(build_extraction_request(self.turn, client.model))
        self.assertNotIn(client.key, json.dumps(request))
        self.assertEqual(len(request["messages"]), 2)
        self.assertEqual(json.loads(request["messages"][1]["content"]),
                         json.loads(json.dumps(asdict(self.turn))))
        tool, = request["tools"]
        self.assertEqual(request["tool_choice"]["function"]["name"], "record_memories")
        item = tool["function"]["parameters"]["properties"]["memories"]["items"]
        self.assertEqual(set(item["required"]), {f.name for f in fields(MemoryCandidate)})
        self.assertFalse(item["additionalProperties"])

    def test_extract_once_then_validate_separately(self):
        second = dict(kind="open_question", quote=self.turn.answer.clarification,
                      subject="mill_agent", commitment="unknown", source_field="clarification")
        client = Mock(model="demo")
        client.complete.return_value = response("record_memories", memories=[self.item, second])
        candidates = extract_memories(self.turn, client)
        client.complete.assert_called_once()
        self.assertEqual(candidates, [MemoryCandidate(**self.item), MemoryCandidate(**second)])
        self.assertEqual([validate_memory(c, self.turn, turn_id=1).speaker for c in candidates],
                         ["user", "mill_agent"])

    def test_empty_extraction_is_valid(self):
        self.assertEqual(parse_candidates(response("record_memories", memories=[])), [])

    def test_missing_truncated_wrong_or_multiple_calls_fail(self):
        truncated = response("record_memories", memories=[])
        truncated["choices"][0]["finish_reason"] = "length"
        multiple = response("record_memories", memories=[])
        multiple["choices"][0]["message"]["tool_calls"] *= 2
        invalid = response("record_memories", memories=[])
        invalid["choices"][0]["message"]["tool_calls"][0]["function"]["arguments"] = "{"
        for raw in [{}, truncated, multiple, invalid, response("answer", memories=[]),
                    response("record_memories"), response("record_memories", memories={})]:
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                parse_candidates(raw)

    def test_reject_bad_batch_including_model_supplied_id(self):
        for bad in [None, {}, dict(self.item, quote=None), dict(self.item, turn_id=7)]:
            with self.subTest(item=bad), self.assertRaisesRegex(ValueError, "index 1"):
                parse_candidates(response("record_memories", memories=[self.item, bad]))

    def test_parser_does_not_certify_quotes(self):
        raw = response("record_memories", memories=[dict(self.item, quote="Invented")])
        candidate, = parse_candidates(raw)
        with self.assertRaisesRegex(ValueError, "verbatim"):
            validate_memory(candidate, self.turn, turn_id=1)
