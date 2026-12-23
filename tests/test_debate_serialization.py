import json
import unittest
from contextlib import redirect_stdout
from dataclasses import replace
from io import StringIO
from unittest.mock import Mock

from symposion.agent.actions import StructuredAnswer
from symposion.domain.profile import EPICTETUS_PROFILE, EPICURUS_PROFILE
from symposion.domain.turn import Answer, Turn
from symposion.knowledge.corpus import Corpus
from symposion.mas.acts import DialogueAct
from symposion.mas.beliefs import Operation
from symposion.mas.centralized import ChairResult, chair
from symposion.mas.debate import structured_exchange_demo
from symposion.mas.decentralized import run_decentralized
from symposion.mas.messages import AssignmentMessage, DebateMessage
from symposion.mas.runtime import Participant, StageResult
from symposion.mas.serialization import PrivateTurn, dumps, loads
from symposion.mas.termination import RoundDecision, TerminationPolicy
from symposion.paths import PACKAGE
from tests.fixtures.arguments import valid_argument


class SerializationTests(unittest.TestCase):
    def test_private_turn_and_corrupt_envelopes(self):
        answer = Answer("", "幸福", "", ("p1",))
        state = PrivateTurn("痛苦？", StageResult("a", answer, None, {}))
        encoded = dumps(state)
        self.assertEqual(loads(encoded, PrivateTurn).turn, Turn("痛苦？", answer))
        for bad in (encoded.replace('"version": 1', '"version": 2'),
                    encoded.replace('"version": 1', '"version": 1, "version": 1'),
                    encoded.replace('["p1"]', '"p1"'), "null", "{"):
            with self.assertRaises(ValueError):
                loads(bad, PrivateTurn)
        with self.assertRaises(ValueError):
            loads(encoded, DebateMessage)
        with self.assertRaises(ValueError):
            PrivateTurn("Q", StageResult("a", None, "failed", {}))

    def test_rejected_progress_and_invalid_stop(self):
        decision = RoundDecision(None, error="invalid", rejected_finish_reason="length",
                                 rejected_calls=({"name": "assess_progress", "arguments": "{"},))
        self.assertEqual(loads(dumps(decision), RoundDecision), decision)
        with self.assertRaises(ValueError):
            loads(dumps(RoundDecision("consensus")), RoundDecision)

    def test_chair_plan_checks_source_excerpts(self):
        graph = valid_argument()
        for hybrid in (True, False):
            openings = tuple(DebateMessage(
                "1-" + a, 1, a, ("chair", b) if hybrid else ("chair",), "opening",
                graph.render(), argument=graph, passage_ids=graph.passage_ids)
                for a, b in (("a", "b"), ("b", "a")))
            plan = chair("Pain?", openings, Mock(model="test"), scripted=True)
            self.assertEqual(loads(dumps(plan), ChairResult, messages=openings), plan)
            task = plan.messages[0]
            self.assertEqual(loads(dumps(task), AssignmentMessage), task)
            data = json.loads(dumps(plan))
            data["payload"]["messages"][0]["payload"]["excerpt"] = "wrong"
            with self.assertRaises(ValueError):
                loads(json.dumps(data), ChairResult, messages=openings)

    def test_exchange_restores_typed_state_and_validates_references(self):
        roster = [Participant(p, Corpus(PACKAGE / "data" / p.agent_id))
                  for p in (EPICTETUS_PROFILE, EPICURUS_PROFILE)]
        with redirect_stdout(StringIO()):
            events = run_decentralized(
                "Pain?", roster, Mock(model="test"), structured=True,
                script_factory=structured_exchange_demo, peer_understanding=True,
                dialogue_acts=True, belief_revision=True, termination=TerminationPolicy())
        self.assertGreaterEqual(len(events), 6)
        snapshots = {}
        for event in events:
            messages = tuple(loads(dumps(e.message), DebateMessage)
                             for e in events if e.round_id <= event.round_id)
            result = event.result
            state = PrivateTurn("Pain?", result, event.beliefs_after)
            previous = snapshots.get(result.agent_id)
            restored = loads(dumps(state), PrivateTurn, messages=messages, previous_beliefs=previous)
            self.assertEqual(restored, state)
            self.assertIsInstance(restored.turn.answer, StructuredAnswer)
            snapshots[result.agent_id] = restored.beliefs_after
            if result.revision:
                self.assertIs(restored.result.revision.operation, Operation.RETAIN)
                self.assertIsInstance(restored.result.decision.act, DialogueAct)
                with self.assertRaises(ValueError):
                    loads(dumps(state), PrivateTurn, messages=messages, previous_beliefs=())
                if event.round_id == 2:
                    revision = replace(result.revision, operation=Operation.NARROW,
                                       statement=result.answer.argument.thesis.text)
                    changed = PrivateTurn(state.question, replace(result, revision=revision),
                                          revision.apply(previous, event.message))
                    self.assertEqual(loads(dumps(changed), PrivateTurn, messages=messages,
                                           previous_beliefs=previous), changed)
                    stale = replace(changed, beliefs_after=previous)
                    with self.assertRaises(ValueError):
                        loads(dumps(stale), PrivateTurn, messages=messages, previous_beliefs=previous)
                self.assertNotIn("reading", json.loads(dumps(event.message))["payload"])
            if event.termination:
                restored_check = loads(dumps(event.termination), RoundDecision, messages=messages)
                self.assertEqual(restored_check, event.termination)
                if restored_check.assessment:
                    bad = replace(restored_check.assessment, supporting_refs=("unknown",))
                    with self.assertRaises(ValueError):
                        loads(dumps(replace(restored_check, assessment=bad)), RoundDecision,
                              messages=messages)
