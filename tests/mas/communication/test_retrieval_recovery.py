"""End a stalled draft turn from current observations without running another retrieval."""

import json
from unittest.mock import patch

from symposion.instrumentation import BudgetedClient
from symposion.mas.communication.context import AgentContext
from symposion.mas.failure_reason import public_failure_reason
from symposion.mas.runtime import prepare_agents, run_stage
from tests.fixtures.debates import draft_args
from tests.fixtures.responses import response
from tests.fixtures.structured_exchange import StructuredExchangeTestCase


class RetrievalRecoveryTests(StructuredExchangeTestCase):
    def setUp(self):
        super().setUp()
        self.corpus = self.roster[1].corpus
        self.key, self.unread = [hit.id for hit in self.corpus.search("pain")]
        self.search = response("search", query="pain")
        self.duplicate = response("search", query="Pain pain")
        self.read = response("read", passage_id=self.key)
        self.draft = draft_args("Pain may be intermittent.", self.key, addressed_to="epictetus")
        self.answer = response("answer", **self.draft)

    def opening(self, *calls, legacy=False, budget=None):
        client = self.client if budget is None else BudgetedClient(self.client, budget, 0)
        _, (agent, actions) = prepare_agents("Pain?", self.roster, client, structured=True)
        context = AgentContext("Pain?", "epicurus", 1, "opening",
                               question_peer_id=None if legacy else "epictetus")
        self.client.complete.reset_mock()
        self.client.complete.side_effect = calls
        result = run_stage(agent, actions, context)
        self.assertEqual(len(agent.session.turns), int(result.answer is not None))
        self.assertEqual(self.client.complete.call_count, len(calls))
        return result

    def test_exhausted_search_exposes_only_current_readings_and_the_bound_answer(self):
        with (patch.object(self.corpus, "search", wraps=self.corpus.search) as search,
              patch.object(self.corpus, "read", wraps=self.corpus.read) as read):
            result = self.opening(self.search, self.read, self.duplicate, self.search, self.answer)
        search.assert_called_once_with("pain")
        read.assert_called_once_with(self.key)
        self.assertIsNone(result.error)
        self.assertEqual(result.metrics["actions"], ["search", "read", "answer"])
        self.assertEqual(result.metrics["retrieval_recovery"], "repeated_search")
        self.assertEqual(result.metrics["correction_count"], 0)
        self.assertTrue(result.metrics["first_pass_valid"])
        replan, closing = [c.args[0] for c in self.client.complete.call_args_list[-2:]]
        self.assertIn(self.unread, str(replan))
        self.assertNotIn(self.unread, str(closing))
        tool, = closing["tools"]
        self.assertEqual(tool["function"]["name"], "answer")
        fields = tool["function"]["parameters"]["properties"]
        for branch in fields["draft"]["items"]["anyOf"]:
            self.assertEqual(branch["properties"]["citations"]["items"]["enum"], [self.key])
        context = json.loads(closing["messages"][-1]["content"])
        self.assertEqual(context["steps_left"], 1)
        self.assertEqual(context["searches"], [])
        self.assertEqual(context["citable_passage_ids"], [self.key])
        self.assertEqual(context["observations"], json.loads(replan["messages"][-1]["content"])["observations"])

    def test_read_after_the_only_replan_is_still_available_on_a_later_rejection(self):
        result = self.opening(self.search, self.duplicate, self.read, self.read, self.answer)
        self.assertEqual(result.answer.citations, (self.key,))
        self.assertEqual(result.metrics["rejection_codes"], ["repeated_search", "repeated_read"])
        self.assertEqual(result.metrics["retrieval_recovery"], "repeated_read")

    def test_duplicate_on_the_last_step_uses_the_reserved_answer_slot(self):
        more = [response("search", query=q) for q in ("pleasure", "virtue", "wisdom")]
        result = self.opening(self.search, self.read, self.duplicate, *more, self.read, self.answer)
        self.assertIsNone(result.error)
        self.assertEqual(result.metrics["actions"], ["search", "read", "search", "search", "search", "answer"])
        self.assertEqual(result.metrics["llm_calls"], 8)
        self.assertEqual(result.metrics["retrieval_recovery"], "repeated_read")

    def test_closing_cannot_bypass_the_token_limit_or_count_a_blocked_request(self):
        calls = [dict(c, usage=dict(prompt_tokens=2, completion_tokens=1))
                 for c in (self.search, self.read, self.duplicate, self.read)]
        result = self.opening(*calls, budget=12)
        self.assertIsNone(result.answer)
        self.assertEqual(result.metrics["budget_stop"], "exhausted")
        self.assertEqual(result.metrics["llm_calls"], 4)
        self.assertEqual(result.metrics["retrieval_recovery_calls"], 0)

    def test_a_rejected_batch_neither_executes_the_other_read_nor_makes_it_citable(self):
        batch = response("search", query="pain")
        other = response("read", passage_id=self.unread)
        batch["choices"][0]["message"]["tool_calls"].extend(other["choices"][0]["message"]["tool_calls"])
        bad = draft_args("Unverified.", self.unread, addressed_to="epictetus")
        with patch.object(self.corpus, "read", wraps=self.corpus.read) as read:
            result = self.opening(self.search, self.read, self.search, batch, response("answer", **bad),
                                  response("answer", claim=bad["draft"][0]))
        read.assert_called_once_with(self.key)
        self.assertIsNone(result.answer)
        self.assertIn("Unread citation", result.error)
        self.assertEqual(result.metrics["actions"], ["search", "read"])
        self.assertEqual(result.metrics["correction_scope"], "claim")
        self.assertEqual(result.metrics["correction_count"], 1)
        self.assertFalse(result.metrics["recovered"])

    def test_decline_is_terminal_and_never_creates_a_public_answer(self):
        empty = response("answer", draft=[], questions=[], target_refs=[])
        result = self.opening(self.search, self.read, self.duplicate, self.read, empty)
        self.assertIsNone(result.answer)
        self.assertIn("insufficient_evidence", result.error)
        self.assertIn("declined", public_failure_reason(result.error))
        self.assertEqual(result.metrics["correction_count"], 0)
        self.assertEqual(result.metrics["actions"], ["search", "read"])
        # Outside the restricted final decision an empty graph is still a correctable error.
        ordinary = self.opening(self.search, self.read, empty, response("answer", draft=self.draft["draft"]))
        self.assertTrue(ordinary.metrics["recovered"])
        self.assertNotIn("retrieval_recovery", ordinary.metrics)

    def test_closing_never_accepts_another_retrieval_or_conflict_retry(self):
        mixed = response("answer", **self.draft)
        mixed["choices"][0]["message"]["tool_calls"].extend(self.search["choices"][0]["message"]["tool_calls"])
        for proposal in (self.search, response("read", passage_id=self.unread), mixed):
            with self.subTest(proposal=proposal):
                result = self.opening(self.search, self.read, self.duplicate, self.read, proposal)
                self.assertIsNone(result.answer)
                self.assertEqual(result.metrics["actions"], ["search", "read"])
                self.assertEqual(result.metrics["correction_count"], 0)
                self.assertEqual(result.metrics["rejection_count"], 2)

    def test_search_hits_unknown_reads_invalid_queries_and_legacy_turns_do_not_unlock_recovery(self):
        for calls, legacy, code in (
            ([self.search, self.search, self.search], False, "repeated_search"),
            ([self.search, self.read, self.search, response("read", passage_id="unknown")], False, "undiscovered_read"),
            ([self.search, self.read, self.search, response("search", query="...")], False, "invalid_query"),
            ([self.search, self.read, self.search, self.read], True, "repeated_read"),
        ):
            with self.subTest(code=code, legacy=legacy):
                result = self.opening(*calls, legacy=legacy)
                self.assertIsNone(result.answer)
                self.assertIn("InvalidRetrieval: " + code, result.error)
                self.assertEqual(result.metrics["rejection_count"], 2)
                self.assertNotIn("retrieval_recovery", result.metrics)
