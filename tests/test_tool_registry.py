import json
import unittest
from contextlib import redirect_stdout
from dataclasses import dataclass, replace
from io import StringIO
from unittest.mock import Mock, patch

from symposion.agent.actions import ActionBatch, AnswerFromMemory, Read, Search
from symposion.agent.session import Session
from symposion.agent.execution import available_actions, compatible
from symposion.agent.policy import ConflictingCalls, parse_action
from symposion.agent.runtime import run
from symposion.agent.state import State
from symposion.agent.tool_registry import DEFAULT_TOOLS, ToolRegistry, ToolSpec
from symposion.knowledge.corpus import Corpus
from tests.test_chat import replies
from tests.test_llm_policy import response


@dataclass(frozen=True)
class LookupTerm:
    term: str


@dataclass(frozen=True)
class ExplainTerm:
    term: str


def lookup(state, action, context):
    return {"tool_results": {**state.tool_results, "definition": action.term.upper()}}


LOOKUP = ToolSpec("lookup_term", LookupTerm, "Look up a term.",
                  lambda state: {"term": {"type": "string"}}, lookup,
                  writes=frozenset({"tool_results"}), read_only=True, batch_safe=True)


class RegistryTests(unittest.TestCase):
    def setUp(self):
        self.corpus = Corpus()
        self.registry = ToolRegistry(DEFAULT_TOOLS)
        self.registry.register(LOOKUP)

    def test_new_tool_runs_with_search_and_exposes_result_to_next_decision(self):
        session = Session(agentic=True, registry=self.registry)
        client = Mock(model="fixture")
        key = self.corpus.search("opinion")[0].id
        batch = response("lookup_term", term="liberty")
        batch["choices"][0]["message"]["tool_calls"].extend(
            replies(key)[0]["choices"][0]["message"]["tool_calls"])
        client.complete.side_effect = [batch, *replies(key)[1:]]
        with redirect_stdout(StringIO()):
            answer = session.ask("Compare", self.corpus, client)
        first, second, _ = [call.args[0] for call in client.complete.call_args_list]
        self.assertIn("lookup_term", [t["function"]["name"] for t in first["tools"]])
        state = json.loads(second["messages"][-1]["content"])
        self.assertEqual(state["tool_results"], {"definition": "LIBERTY"})
        self.assertEqual(state["steps_left"], 4)
        self.assertEqual(answer.citations, (key,))
        self.assertIsNone(Session().registry.named("lookup_term"))

    def test_dependency_must_exist_before_batch(self):
        dependent = replace(LOOKUP, name="explain_term", action=ExplainTerm,
                            requires=frozenset({"result:definition"}))
        self.registry.register(dependent)
        self.assertNotIn(ExplainTerm, available_actions(State("x"), 5, False, self.registry))
        state = State("x", tool_results={"definition": "LIBERTY"})
        self.assertIn(ExplainTerm, available_actions(state, 5, False, self.registry))
        self.assertFalse(compatible([LOOKUP, dependent]))
        with patch.object(self.corpus, "search") as search:
            with self.assertRaisesRegex(ValueError, "Unavailable"):
                run("x", lambda _: ActionBatch((Search("x"), Read("not-yet-known"))),
                    self.corpus, 5, agentic=True, registry=self.registry)
            search.assert_not_called()

    def test_terminal_unsafe_and_overlapping_updates_cannot_batch(self):
        with self.assertRaisesRegex(ValueError, "read-only"):
            ToolRegistry([replace(LOOKUP, read_only=False)])
        terminal = DEFAULT_TOOLS.named("answer_from_memory")
        self.assertFalse(compatible([LOOKUP, terminal]))
        self.assertFalse(compatible([replace(LOOKUP, batch_safe=False), DEFAULT_TOOLS.named("search")]))
        self.assertFalse(compatible([LOOKUP, replace(LOOKUP, name="other", action=ExplainTerm)]))
        with self.assertRaisesRegex(ValueError, "Incompatible"):
            run("x", lambda _: ActionBatch((LookupTerm("x"), AnswerFromMemory("x"))),
                self.corpus, 5, agentic=True, registry=self.registry)

    def test_non_batchable_tool_rejected_before_handler(self):
        handler = Mock()
        registry = ToolRegistry(DEFAULT_TOOLS)
        registry.register(replace(LOOKUP, batch_safe=False, handler=handler))
        batch = response("lookup_term", term="x")
        batch["choices"][0]["message"]["tool_calls"].extend(
            response("search", query="opinion")["choices"][0]["message"]["tool_calls"])
        with self.assertRaises(ConflictingCalls):
            parse_action(batch, agentic=True, retrieval=True, registry=registry)
        handler.assert_not_called()

    def test_registration_and_handler_contracts(self):
        for invalid in (LOOKUP, replace(LOOKUP, name="other"),
                        replace(LOOKUP, name="bad", action=ExplainTerm, writes=frozenset({"step"}))):
            with self.assertRaises(ValueError):
                self.registry.register(invalid)
        registry = ToolRegistry([replace(LOOKUP, handler=lambda *_: {"question": "changed"})])
        with self.assertRaisesRegex(ValueError, "Undeclared"):
            run("x", lambda _: LookupTerm("x"), self.corpus, agentic=True, registry=registry)
