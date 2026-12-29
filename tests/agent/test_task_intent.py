import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import FrozenInstanceError, asdict, replace
from io import StringIO
from unittest.mock import Mock

from symposion.agent.actions import Answer
from symposion.agent.dialogue import execute_turn
from symposion.agent.intent import DialogueSource, EvidenceScope, TaskIntent, TaskType, check_goal
from symposion.agent.session import Session
from symposion.agent.state import Observation, State
from symposion.agent.tools import DEFAULT_TOOLS, ToolRegistry
from symposion.agent.turn_request import build_request
from symposion.knowledge.corpus import Corpus
from tests.fixtures.responses import replies


class TaskIntentTests(unittest.TestCase):
    def setUp(self):
        self.goal = TaskIntent(TaskType.COMPARE, EvidenceScope.HYBRID, DialogueSource.RECENT)
        self.state = State("Compare", task_intent=self.goal)
        self.corpus = Corpus()
        self.key = self.corpus.search("opinion")[0].id

    def test_schema_round_trip_and_validation(self):
        data = json.loads(json.dumps(asdict(self.goal)))
        self.assertEqual(TaskIntent.from_dict(data), self.goal)
        self.assertEqual(set(data), set(TaskIntent.schema()["required"]))
        for change in (dict(task_type="other"), dict(needs_clarification="false"),
                       dict(dialogue_source="none"), dict(evidence_scope="corpus"),
                       dict(task_type="remember"), dict(dialogue_source="older"), dict(extra=True)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                TaskIntent.from_dict({**data, **change})
        del data["needs_clarification"]
        with self.assertRaises(ValueError):
            TaskIntent.from_dict(data)

    def test_goal_is_protected_across_steps(self):
        with self.assertRaises(FrozenInstanceError):
            self.goal.task_type = TaskType.RECALL
        with self.assertRaises(ValueError):
            ToolRegistry([replace(DEFAULT_TOOLS.named("search"), writes=frozenset({"task_intent"}))])
        with self.assertRaises(TypeError):
            State("x", task_intent={})

    def test_dialogue_sources_and_clarification(self):
        recent = State("Recall", task_intent=TaskIntent("recall", "dialogue", "recent"))
        self.assertEqual(check_goal(recent).evidence_gaps, ("missing_history",))
        self.assertFalse(check_goal(recent, has_history=True).evidence_gaps)
        current = State("Remember", task_intent=TaskIntent("remember", "dialogue", "current"))
        self.assertEqual(check_goal(current).pending, ("answer",))
        unclear = replace(current, task_intent=TaskIntent("discuss", "dialogue", "current", True))
        self.assertIn("clarification", check_goal(unclear).pending)

    def test_missing_history_and_missing_read_are_distinct(self):
        check = check_goal(self.state)
        self.assertEqual(check.pending, ("read_corpus", "answer"))
        self.assertEqual(check.evidence_gaps, ("missing_history",))
        self.assertFalse(check_goal(self.state, has_history=True).evidence_gaps)

    def test_citations_are_checked_against_read_ids(self):
        state = State("Explain", observations=(Observation("a", "text"),),
                      task_intent=TaskIntent("explain", "corpus", "none"))
        for ids in ((), ("b",), ("a", "a")):
            self.assertIn("valid_citations", check_goal(state, Answer("", "I", "", ids)).pending)
        self.assertFalse(check_goal(state, Answer("", "I", "", ("a",))).pending)

    def test_goal_in_requests_and_final_report_without_extra_calls(self):
        client = Mock(model="fixture")
        client.complete.side_effect = replies(self.key)
        report = Mock()
        with redirect_stdout(StringIO()):
            execute_turn("Compare", self.corpus, client, agentic=True,
                         task_intent=self.goal, on_goal_check=report)
        self.assertEqual(client.complete.call_count, 3)
        for call in client.complete.call_args_list:
            context = json.loads(call.args[0]["messages"][-1]["content"])
            self.assertEqual(context["task_intent"], asdict(self.goal))
        self.assertEqual(context["goal_check"]["pending"], ["answer"])
        self.assertEqual(report.call_args.args[0].pending, ())
        self.assertEqual(report.call_args.args[0].evidence_gaps, ("missing_history",))

    def test_gap_is_reported_and_intent_does_not_leak_into_next_turn(self):
        session = Session(agentic=True)
        client = Mock(model="fixture")
        client.complete.side_effect = replies(self.key) * 2
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()) as log:
            session.ask("Compare", self.corpus, client, task_intent=self.goal, metrics=True)
            session.ask("Another task", self.corpus, client)
        check = json.loads(log.getvalue())["goal_check"]
        self.assertEqual(check["evidence_gaps"], ["missing_history"])
        request = client.complete.call_args_list[3].args[0]
        self.assertNotIn("task_intent", json.dumps(request))
        self.assertNotIn("goal_check", json.dumps(request))
        self.assertEqual(request["tools"], build_request(State("x"), "fixture", agentic=True)["tools"])
