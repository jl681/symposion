import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from unittest.mock import Mock, patch

from symposion.agent.session import Session
from symposion.agent.dialogue import execute_turn
from symposion.agent.tool_registry import InvalidRetrieval
from symposion.evaluation import routing
from symposion.knowledge.corpus import Corpus
from tests.test_chat import replies
from tests.test_llm_policy import response


def read(key):
    return response("read", passage_id=key)


class ActionRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.corpus = Corpus()
        self.key, self.other = [h.id for h in self.corpus.search("opinion")[:2]]
        self.search, self.read, self.answer = replies(self.key)
        self.client = Mock(model="fixture")
        output = redirect_stdout(StringIO())
        output.__enter__()
        self.addCleanup(output.__exit__, None, None, None)

    def trial(self, *responses):
        self.client.complete.side_effect = responses
        case = dict(id="R06", question="Explain", route="corpus")
        return routing.evaluate_case(case, routing.load_pilot(), self.client, self.corpus, Mock())

    def test_repeat_keeps_state_and_can_answer_without_rereading(self):
        with patch.object(self.corpus, "read", wraps=self.corpus.read) as reader:
            row = self.trial(self.search, self.read, self.read, self.answer)
        reader.assert_called_once_with(self.key)
        before, after = [c.args[0] for c in self.client.complete.call_args_list[-2:]]
        self.assertEqual(before["messages"][1:], after["messages"][1:])
        self.assertIn("Already read", after["messages"][0]["content"])
        self.assertEqual(before["tools"], after["tools"])
        event, = row["rejections"]
        self.assertEqual((event["step"], event["code"]), (3, "repeated_read"))
        self.assertEqual(event["read_ids"], [self.key])
        self.assertEqual(row["action_path"], ["search", "read", "answer"])
        self.assertEqual(row["actions"], ["search", "read", "read", "answer"])
        self.assertIn(self.other, event["unread_ids"])
        self.assertEqual(row["metrics"]["llm_calls"], 4)
        summary = routing.summarize([row])
        self.assertEqual(summary["completed_after_replan"], 1)
        self.assertEqual(summary["rejection_counts"], {"repeated_read": 1})

    def test_unknown_id_can_be_replaced_with_valid_read(self):
        row = self.trial(self.search, read("untrusted-invented-id"), self.read, self.answer)
        event, = row["rejections"]
        self.assertEqual(event["code"], "undiscovered_read")
        self.assertEqual(event["passage_id"], "untrusted-invented-id")
        retry, following = [c.args[0] for c in self.client.complete.call_args_list[-2:]]
        self.assertNotIn("untrusted-invented-id", str(retry))
        self.assertNotIn("Previous retrieval rejected", str(following))
        self.assertTrue(row["completed"])

    def test_one_retry_per_turn_even_after_successful_action(self):
        row = self.trial(self.search, self.search, self.read, self.read)
        self.assertEqual([e["retry"] for e in row["rejections"]], [True, False])
        self.assertEqual(row["rejections"][0]["code"], "repeated_search")
        self.assertIn("repeated_read", row["error"])
        self.assertEqual(row["metrics"]["llm_calls"], 4)
        self.assertEqual(routing.summarize([row])["completed_after_replan"], 0)

    def test_no_partial_batch_or_extra_recall(self):
        batch = response("recall_memory", query="speech")
        batch["choices"][0]["message"]["tool_calls"].extend(
            read("unknown")["choices"][0]["message"]["tool_calls"])
        self.client.complete.side_effect = [self.search, batch, self.read, self.answer]
        recall = Mock()
        execute_turn("test", self.corpus, self.client, agentic=True, recall=recall)
        recall.assert_not_called()

    def test_rejected_batch_does_not_satisfy_hybrid_route(self):
        batch = response("recall_memory", query="speech", evidence_scope="hybrid")
        batch["choices"][0]["message"]["tool_calls"].extend(
            read("unknown")["choices"][0]["message"]["tool_calls"])
        self.client.complete.side_effect = [self.search, batch, self.read, self.answer]
        case = dict(id="R07", route="hybrid", question="Compare")
        row = routing.evaluate_case(case, routing.load_pilot(), self.client, self.corpus, Mock())
        self.assertEqual(row["rejections"][0]["actions"], ["read", "recall_memory"])
        self.assertNotIn("recall_memory", row["action_path"])
        self.assertTrue(row["completed"])
        self.assertFalse(row["route_ok"])

    def test_invalid_search_replans_before_querying_corpus(self):
        with patch.object(self.corpus, "search", wraps=self.corpus.search) as search:
            row = self.trial(response("search", query="自由"), self.search, self.read, self.answer)
        search.assert_called_once_with("opinion")
        self.assertEqual(row["rejections"][0]["code"], "invalid_query")
        self.assertTrue(row["completed"])

    def test_failure_does_not_append_turn(self):
        session = Session(agentic=True)
        self.client.complete.side_effect = [self.search, read("missing"), read("missing")]
        with self.assertRaises(InvalidRetrieval), redirect_stderr(StringIO()) as log:
            session.ask("test", self.corpus, self.client, metrics=True)
        self.assertEqual(session.turns, [])
        metrics = json.loads(log.getvalue().splitlines()[-1])
        self.assertEqual(metrics["answer"]["llm_calls"], 3)
        self.assertEqual(metrics["rejected_actions"], ["undiscovered_read"] * 2)

    def test_legacy_and_handler_errors_are_not_retried(self):
        self.client.complete.side_effect = [self.search, self.read, self.read]
        with self.assertRaises(InvalidRetrieval):
            execute_turn("test", self.corpus, self.client)
        self.client.complete.side_effect = [self.search, self.read]
        with patch.object(self.corpus, "read", side_effect=OSError("offline")), self.assertRaises(OSError):
            execute_turn("test", self.corpus, self.client, agentic=True)
        self.assertEqual(self.client.complete.call_count, 5)

    def test_final_step_cannot_expand_tool_space(self):
        row = self.trial(self.search, self.read, read(self.other),
                         response("search", query="liberty"), response("search", query="truth"),
                         self.read, self.answer)
        final = self.client.complete.call_args.args[0]
        self.assertEqual([t["function"]["name"] for t in final["tools"]], ["answer"])
        self.assertEqual(row["rejections"][0]["step"], 6)
        self.assertTrue(row["completed"])
