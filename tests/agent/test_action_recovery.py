import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from unittest.mock import Mock, patch

from symposion.agent.actions import Read, Search
from symposion.agent.dialogue import execute_turn
from symposion.agent.runtime import run
from symposion.agent.session import Session
from symposion.agent.tools import InvalidRetrieval
from symposion.knowledge.corpus import Corpus
from tests.fixtures.responses import replies, response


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
        self.rejections = []
        self.decisions = []
        return execute_turn("Explain", self.corpus, self.client, agentic=True,
                            on_rejection=self.rejections.append, on_decision=self.decisions.append)

    def test_repeat_keeps_state_and_can_answer_without_rereading(self):
        with patch.object(self.corpus, "read", wraps=self.corpus.read) as reader:
            turn = self.trial(self.search, self.read, self.read, self.answer)
        reader.assert_called_once_with(self.key)
        before, after = [c.args[0] for c in self.client.complete.call_args_list[-2:]]
        self.assertEqual(before["messages"][1:], after["messages"][1:])
        self.assertIn("Already read", after["messages"][0]["content"])
        self.assertEqual(before["tools"], after["tools"])
        event, = self.rejections
        self.assertEqual((event["step"], event["code"]), (3, "repeated_read"))
        self.assertEqual(event["read_ids"], [self.key])
        self.assertEqual(turn.answer.citations, (self.key,))
        self.assertEqual([type(action).__name__ for action in self.decisions],
                         ["Search", "Read", "Read", "Answer"])
        self.assertIn(self.other, event["unread_ids"])
        self.assertEqual(self.client.complete.call_count, 4)

    def test_unknown_id_can_be_replaced_with_valid_read(self):
        turn = self.trial(self.search, read("untrusted-invented-id"), self.read, self.answer)
        event, = self.rejections
        self.assertEqual(event["code"], "undiscovered_read")
        self.assertEqual(event["passage_id"], "untrusted-invented-id")
        retry, following = [c.args[0] for c in self.client.complete.call_args_list[-2:]]
        self.assertNotIn("untrusted-invented-id", str(retry))
        self.assertNotIn("Previous retrieval rejected", str(following))
        self.assertEqual(turn.answer.citations, (self.key,))

    def test_one_retry_per_turn_even_after_successful_action(self):
        with self.assertRaisesRegex(InvalidRetrieval, "repeated_read"):
            self.trial(self.search, self.search, self.read, self.read)
        self.assertEqual([event["retry"] for event in self.rejections], [True, False])
        self.assertEqual(self.rejections[0]["code"], "repeated_search")
        self.assertEqual(self.client.complete.call_count, 4)

    def test_runtime_rejects_an_otherwise_legal_read_in_the_final_decision(self):
        search = Search("opinion")
        decisions = iter([search, Read(self.key), search, search, Read(self.other)])
        events = []
        with (patch.object(self.corpus, "read", wraps=self.corpus.read) as reader,
              self.assertRaisesRegex(ValueError, "Expected only answer")):
            run("Explain", lambda _: next(decisions), self.corpus, max_steps=6, agentic=True,
                finish_on_repeat=True, on_rejection=events.append)
        reader.assert_called_once_with(self.key)
        self.assertEqual([(e["step"], e["retry"], e["finish"]) for e in events],
                         [(3, True, False), (3, False, True)])

    def test_invalid_read_rejects_entire_batch_before_search(self):
        batch = response("search", query="liberty")
        batch["choices"][0]["message"]["tool_calls"].extend(
            read("unknown")["choices"][0]["message"]["tool_calls"])
        with patch.object(self.corpus, "search", wraps=self.corpus.search) as search:
            turn = self.trial(self.search, batch, self.read, self.answer)
        search.assert_called_once_with("opinion")
        self.assertEqual(self.rejections[0]["code"], "undiscovered_read")
        self.assertEqual(turn.answer.citations, (self.key,))

    def test_invalid_search_replans_before_querying_corpus(self):
        with patch.object(self.corpus, "search", wraps=self.corpus.search) as search:
            turn = self.trial(response("search", query="自由"), self.search, self.read, self.answer)
        search.assert_called_once_with("opinion")
        self.assertEqual(self.rejections[0]["code"], "invalid_query")
        self.assertEqual(turn.answer.citations, (self.key,))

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
        turn = self.trial(self.search, self.read, read(self.other),
                          response("search", query="liberty"), response("search", query="truth"),
                          self.read, self.answer)
        final = self.client.complete.call_args.args[0]
        self.assertEqual([t["function"]["name"] for t in final["tools"]], ["answer"])
        self.assertEqual(self.rejections[0]["step"], 6)
        self.assertEqual(turn.answer.citations, (self.key,))
