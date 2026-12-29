import json
import unittest
from contextlib import redirect_stdout
from dataclasses import dataclass, replace
from io import StringIO
from unittest.mock import Mock, patch

from symposion.agent import tools
from symposion.agent.actions import ActionBatch, Answer, Read, Search, StructuredAnswer
from symposion.agent.session import Session
from symposion.agent.execution import available_actions, compatible
from symposion.agent.policy import ConflictingCalls, parse_action
from symposion.agent.runtime import run
from symposion.agent.state import Observation, State
from symposion.agent.tools import DEFAULT_TOOLS, ToolRegistry, ToolSpec
from symposion.domain.profile import MILL_PROFILE
from symposion.knowledge.corpus import Corpus
from tests.fixtures.responses import replies, response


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


class BuiltinToolTests(unittest.TestCase):
    def test_public_actions_resolve_to_the_registered_tools(self):
        from symposion import agent

        for action, spec in ((agent.Search("pain"), tools.SEARCH), (agent.Read("p1"), tools.READ),
                             (agent.Answer("", "Claim", "", ("p1",)), tools.ANSWER)):
            with self.subTest(tool=spec.name):
                self.assertIs(DEFAULT_TOOLS.for_action(action), spec)
                self.assertIs(DEFAULT_TOOLS.named(spec.name), spec)

    def test_structured_mode_only_replaces_answer_in_the_speaker_registry(self):
        registry = ToolRegistry([*DEFAULT_TOOLS, LOOKUP])
        speaker = tools.tools_for(MILL_PROFILE, registry, structured=True)
        self.assertEqual([s.name for s in speaker], ["search", "read", "answer", "lookup_term"])
        for name in ("search", "read", "lookup_term"):
            self.assertIs(speaker.named(name), registry.named(name))
        self.assertIs(speaker.named("answer").action, StructuredAnswer)
        self.assertIs(registry.named("answer").action, Answer)
        self.assertIsNone(DEFAULT_TOOLS.named("lookup_term"))

    def test_peer_constraints_and_repair_stay_local_to_one_request(self):
        registry = tools.tools_for(MILL_PROFILE, structured=True)
        state = State("Why?", observations=(Observation("book_s1", "Evidence"),))
        spec = registry.named("answer")
        params = spec.schema(state)["function"]["parameters"]
        self.assertEqual(params["required"], ["argument", "target_refs", "endorsed_refs"])
        targets = params["properties"]["target_refs"]
        targets["items"]["enum"] = ["p1"]
        repair = tools.single_step_answer(registry, state, targets, statement="Updated claim")
        retry = repair.named("answer").schema(state)["function"]["parameters"]
        self.assertEqual(retry["required"], ["nodes", "warrant", "target_refs", "endorsed_refs"])
        self.assertEqual(retry["properties"]["target_refs"]["items"]["enum"], ["p1"])
        self.assertIn("$revision", retry["properties"]["nodes"]["items"]["properties"]["text"]["description"])
        next_state = State("Why?", observations=(Observation("book_s2", "Other evidence"),))
        fresh = spec.schema(next_state)["function"]["parameters"]["properties"]
        self.assertNotIn("enum", fresh["target_refs"]["items"])
        fields = fresh["argument"]["properties"]["nodes"]["items"]["properties"]
        self.assertNotIn("$revision", fields["text"]["description"])
        self.assertEqual(fields["citations"]["items"]["enum"], ["book_s2"])

    def test_reversed_provider_batch_uses_registry_order_and_existing_candidates(self):
        corpus = Corpus()
        key = corpus.search("opinion")[0].id
        batch = response("read", passage_id=key)
        batch["choices"][0]["message"]["tool_calls"].extend(
            response("search", query="infallible")["choices"][0]["message"]["tool_calls"])
        proposal = parse_action(batch, agentic=True, retrieval=True)
        self.assertEqual(proposal, ActionBatch((Search("infallible"), Read(key))))
        steps = iter([Search("opinion"), proposal, Answer("", "Fallibility", "", (key,))])
        state, answer = run("Why?", lambda _: next(steps), corpus, max_steps=5, agentic=True)
        self.assertEqual([search.query for search in state.searches], ["opinion", "infallible"])
        self.assertEqual(state.step, 4)
        self.assertEqual(state.read_ids, {key})
        self.assertEqual(answer.citations, (key,))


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
        self.assertNotIn(ExplainTerm, available_actions(State("x"), 5, self.registry))
        state = State("x", tool_results={"definition": "LIBERTY"})
        self.assertIn(ExplainTerm, available_actions(state, 5, self.registry))
        self.assertFalse(compatible([LOOKUP, dependent]))
        with patch.object(self.corpus, "search") as search:
            with self.assertRaisesRegex(ValueError, "Unavailable"):
                run("x", lambda _: ActionBatch((Search("x"), Read("not-yet-known"))),
                    self.corpus, 5, agentic=True, registry=self.registry)
            search.assert_not_called()

    def test_terminal_unsafe_and_overlapping_updates_cannot_batch(self):
        with self.assertRaisesRegex(ValueError, "read-only"):
            ToolRegistry([replace(LOOKUP, read_only=False)])
        terminal = DEFAULT_TOOLS.named("answer")
        self.assertFalse(compatible([LOOKUP, terminal]))
        self.assertFalse(compatible([replace(LOOKUP, batch_safe=False), DEFAULT_TOOLS.named("search")]))
        self.assertFalse(compatible([LOOKUP, replace(LOOKUP, name="other", action=ExplainTerm)]))
        with self.assertRaisesRegex(ValueError, "Incompatible"):
            run("x", lambda _: ActionBatch((LookupTerm("x"), Answer("", "x", "", ("p1",)))),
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
