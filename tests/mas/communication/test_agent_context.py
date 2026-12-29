import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import replace
from io import StringIO
from unittest.mock import Mock

from symposion.agent.philosopher import PhilosopherAgent
from symposion.agent.tools import tools_for
from symposion.agent.turn_request import DEBATE_INTENT
from symposion.domain.profile import EPICTETUS_PROFILE
from symposion.knowledge.corpus import Corpus
from symposion.mas.communication.context import AgentContext
from symposion.mas.communication.messages import AssignmentMessage, CHALLENGES, DebateMessage
from symposion.mas.runtime import run_stage
from symposion.paths import PACKAGE
from tests.fixtures.arguments import valid_argument
from tests.fixtures.debates import structured_call, structured_turn


class AgentContextTests(unittest.TestCase):
    def setUp(self):
        profile = EPICTETUS_PROFILE
        corpus = Corpus(PACKAGE / "data" / profile.agent_id)
        self.key = corpus.search("pain")[0].id
        self.client = Mock(model="test")
        self.agent = PhilosopherAgent(profile, corpus, self.client,
                                      registry=tools_for(profile, structured=True))
        graph = valid_argument()
        source = DebateMessage("1-peer", 1, "peer", ("chair",), "opening", graph.render(),
                               argument=graph, passage_ids=graph.passage_ids)
        self.peer = replace(source, recipient_ids=(profile.agent_id,))
        self.task = AssignmentMessage.from_opening(source, profile.agent_id, "p1", "scope")
        self.context = AgentContext("Pain?", profile.agent_id, 2, "response", [self.task])

    def test_context_is_a_snapshot_and_rejects_invalid_deliveries(self):
        messages = [self.peer]
        peer = replace(self.context, inbox=messages, stage="objection")
        messages.clear()
        self.assertEqual(peer.peers, (self.peer,))
        self.assertIsNone(peer.assignment)
        for patch in (dict(agent_id="other"), dict(round_id=1), dict(round_id=3),
                      dict(stage="reply"), dict(inbox=()), dict(inbox=(self.peer, self.task)),
                      dict(inbox=(self.task, self.peer))):
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                replace(self.context, **patch)

    def test_peer_inbox_without_stage_still_validates_response_targets(self):
        self.client.complete.side_effect = (
            structured_turn(self.key, "Invalid", ("q1",))
            + [structured_call("Repaired", self.key, ("p1",))])
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            answer = self.agent.ask("Pain?", inbox=(self.peer,), task_intent=DEBATE_INTENT)
        self.assertEqual(answer.target_refs, ("p1",))
        self.assertEqual(self.client.complete.call_count, 4)

    def test_wrong_question_agent_or_duplicate_inbox_stops_before_call(self):
        for context, inbox in ((replace(self.context, question="Another?"), ()),
                               (AgentContext("Pain?", "other", 1, "opening"), ()),
                               (self.context, (self.peer,))):
            with self.assertRaises(ValueError):
                self.agent.ask("Pain?", agent_context=context, inbox=inbox, task_intent=DEBATE_INTENT)
        self.client.complete.assert_not_called()
        self.assertFalse(self.agent.session.turns)

    def test_chair_task_survives_repair_but_does_not_replace_question_in_history(self):
        self.client.complete.side_effect = (
            structured_turn(self.key, "Response", ("p1",))
            + [structured_call("Repaired", self.key)] + structured_turn(self.key, "Next"))
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            result = run_stage(self.agent, [], self.context)
            self.assertIsNone(result.error)
            self.assertTrue(result.metrics["recovered"])
            self.assertEqual(self.agent.session.turns[0].question, "Pain?")
            self.agent.ask("Next?", metrics=True)
        requests = [call.args[0] for call in self.client.complete.call_args_list]
        self.assertEqual(len(requests), 7)
        for request in requests[:4]:
            data = json.loads(request["messages"][-1]["content"])
            self.assertEqual((data["question"], data["round_id"], data["stage"]),
                             ("Pain?", 2, "response"))
            self.assertEqual(data["chair_question"], CHALLENGES["scope"])
            self.assertEqual(data["chair_assignment"]["payload"]["excerpt"], self.task.payload.excerpt)
            self.assertNotIn("target_message_id", data)
            self.assertNotIn("inbox", data)
            self.assertNotIn("mill_p1", str(request))
        self.assertIn("Use target_refs=[] for a chair assignment", requests[3]["messages"][0]["content"])
        for request in requests[4:]:
            self.assertEqual(request["messages"][1], dict(role="user", content="Pain?"))
            self.assertNotIn("chair_assignment", str(request))
            self.assertNotIn(self.task.payload.excerpt, str(request))
            self.assertNotIn("round_id", json.loads(request["messages"][-1]["content"]))

    def test_peer_prompt_retains_target_with_metrics(self):
        peer = replace(self.context, inbox=(self.peer,), stage="objection")
        self.client.complete.side_effect = structured_turn(self.key, "Objection", ("p1",))
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            self.agent.ask(peer.question, metrics=True, agent_context=peer, task_intent=DEBATE_INTENT)
        for call in self.client.complete.call_args_list:
            data = json.loads(call.args[0]["messages"][-1]["content"])
            self.assertEqual(data["stage"], "objection")
            self.assertEqual(data["target_message_id"], self.peer.id)
            self.assertNotIn("chair_assignment", data)
