"""The experimental format changes representation while keeping the selected exchange fixed."""

from dataclasses import asdict, replace

from symposion.agent.dialogue import execute_turn
from symposion.agent.tools import InvalidAnswer, tools_for
from symposion.agent.tools.structured_answer import _decode
from symposion.agent.turn_request import DEBATE_INTENT
from symposion.domain.argument import Argument
from symposion.domain.response_graph import CitedResponse, DialogueMove
from symposion.mas.communication.context import AgentContext
from symposion.mas.communication.messages import DebateMessage, eligible_focus_refs
from symposion.mas.deliberation.acts import ActDecision, DialogueAct
from symposion.mas.deliberation.beliefs import Operation, Revision, initialize
from symposion.mas.deliberation.targets import target_candidates
from symposion.mas.deliberation.understanding import PeerReading, read_peer
from symposion.mas.memory.ownership import MemoryAccess, RecordKind
from symposion.mas.memory.shared import extract_shared_memories
from tests.fixtures.debates import draft_args, summary
from tests.fixtures.questions import publication
from tests.fixtures.responses import response
from tests.fixtures.structured_exchange import StructuredExchangeTestCase


class RelaxedGraphTests(StructuredExchangeTestCase):
    def setUp(self):
        super().setUp()
        self.actor, self.peer = "epictetus", "epicurus"
        self.own = publication(self.actor, (self.peer,))
        self.target = publication(self.peer, (self.actor,), questions=(("q1", self.actor),))
        self.reading = PeerReading(self.actor, self.peer, self.target.id, "p1", "Thesis", "Reason", "", "")
        self.ctx = AgentContext("Pain?", self.actor, 2, "response", (self.target,),
                                question_peer_id=self.peer, target_message_id=self.target.id,
                                act_responses=True, relaxed_graph=True)
        self.detail = dict(role="observation", basis="textual", citations=[self.keys[0]],
                           text="The passage also mentions a limp.", support=[])

    def send(self, act, args, *, retry=None, focus="p1", statement="", cited=True):
        speaker = self.roster[0]
        reading = replace(self.reading, focus_ref=focus)
        beliefs = initialize(self.own)
        revision = Revision(beliefs, beliefs[0].id, Operation.NARROW if statement else Operation.RETAIN,
                            statement, "Private decision", reading.message_id, focus)
        ctx = replace(self.ctx, fixed_passage_ids=(self.keys[0],) if cited else ())
        self.client.complete.side_effect = [response("answer", **args), response("answer", **(retry or args))]
        return execute_turn(ctx.question, speaker.corpus, self.client, agentic=True, profile=speaker.profile,
                            task_intent=DEBATE_INTENT, registry=tools_for(speaker.profile, structured=True),
                            agent_context=ctx, reading=reading, decision=ActDecision(DialogueAct(act), "Why", "Goal"),
                            revision=revision).answer

    def message(self, answer, act, *, reverse=False):
        actor, peer = (self.peer, self.actor) if reverse else (self.actor, self.peer)
        return DebateMessage(f"2-{actor}", 2, actor, (peer,), "response", answer.argument.render(),
                             f"1-{peer}", answer.citations, answer.target_refs, answer.argument, act,
                             answer.endorsed_refs)

    def test_observation_is_visible_and_addressable_without_becoming_a_premise(self):
        args = draft_args("A distinction.", self.keys[0], None)
        args["draft"].append(self.detail)
        answer = self.send("distinguish", args)
        self.assertIsInstance(answer.argument, CitedResponse)
        msg = self.message(answer, "distinguish")
        self.assertEqual(msg.target_refs, ("p1",))
        self.assertIn("o1", eligible_focus_refs(msg, self.peer))
        self.assertTrue(all("o1" not in step.premises for step in answer.argument.inferences))
        self.client.complete.side_effect = [summary("o1")]
        reading = read_peer(self.client, self.peer, self.ctx.question, msg)
        self.assertEqual(reading.focus_ref, "o1")
        with self.assertRaises(ValueError):
            reading.check(self.peer, self.target)
        with self.assertRaises(ValueError):
            replace(msg, endorsed_refs=("o1",))
        with self.assertRaises(ValueError):
            Argument.from_dict(asdict(msg.argument))
        with self.assertRaisesRegex(ValueError, "peer focus"):
            replace(self.own, argument=msg.argument, body=msg.body, passage_ids=msg.passage_ids)
        with self.assertRaises(InvalidAnswer):
            _decode(args, True, draft=True, focus_ref="p1")

    def test_relaxed_graph_requires_a_fixed_response_experiment(self):
        for change in (dict(act_responses=False), dict(target_message_id=None), dict(relaxed_graph="false")):
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, "Relaxed graphs"):
                replace(self.ctx, **change)
        with self.assertRaisesRegex(ValueError, "fixed evidence"):
            self.send("distinguish", {}, cited=False)
        self.client.complete.assert_not_called()

    def test_relaxation_does_not_reclassify_disconnected_claims_or_excuse_unread_evidence(self):
        for detail in (dict(self.detail, role="premise"), dict(self.detail, basis="application"),
                       dict(self.detail, citations=[]), dict(self.detail, citations=["unread"]),
                       dict(self.detail, support=[dict(premises=[1], warrant="From the core.")])):
            args = draft_args("Claim.", self.keys[0], None)
            args["draft"].append(detail)
            with self.subTest(detail=detail), self.assertRaises(InvalidAnswer):
                self.send("distinguish", args, retry=dict(draft=args["draft"]))
        args = draft_args("Claim.", self.keys[0], None)
        args["draft"].insert(1, self.detail)
        args["draft"][2]["support"][0]["premises"] = [1, 2]
        with self.assertRaisesRegex(InvalidAnswer, "Unknown premise"):
            _decode(args, True, draft=True, focus_ref="p1", relaxed=True)

    def test_unknown_is_distinct_from_false_and_cannot_create_shared_agreement(self):
        args = draft_args("A common point.", self.keys[0], None)
        self.assertFalse(self.send("agree", args).argument.unknown_refs)
        for value in ("unknown", None):
            if value is None:
                del args["draft"][1]["endorse"]
            else:
                args["draft"][1]["endorse"] = value
            ans = self.send("agree", args)
            self.assertEqual(ans.argument.unknown_refs, ("t1",))
            self.assertFalse(ans.endorsed_refs)
            with self.assertRaisesRegex(ValueError, "unknown"):
                replace(ans, endorsed_refs=("t1",))
        other = self.send("agree", draft_args("A common point.", self.keys[0], None, endorse=True, include_question=False))
        messages = (self.own, self.target, self.message(ans, "agree"), self.message(other, "agree", reverse=True))
        access = MemoryAccess("u", "d", (self.actor, self.peer), "decentralized", 3,
                              messages, explicit_targets=True)
        self.assertFalse(any(r.ownership.kind is RecordKind.AGREEMENT for r in extract_shared_memories(access)))
        for bad in ("true", "false", 1, None):
            args["draft"][1]["endorse"] = bad
            with self.subTest(bad=bad), self.assertRaisesRegex(InvalidAnswer, "boolean"):
                _decode(args, True, draft=True, focus_ref="p1", relaxed=True)

    def test_conversational_move_has_no_thesis_inference_or_commitment(self):
        args = dict(point="The peer distinguishes two cases.", response="The boundary is unclear.",
                    reason="The reply depends on duration.", questions=[dict(text="How long?", addressed_to=self.peer)])
        answer = self.send("clarify", args, focus="q1", cited=False)
        self.assertIsInstance(answer.argument, DialogueMove)
        self.assertIsNone(answer.argument.thesis)
        self.assertFalse(answer.argument.inferences or answer.endorsed_refs or answer.citations)
        move, question = answer.argument.nodes
        with self.assertRaisesRegex(ValueError, "dialogue move"):
            replace(answer.argument, nodes=(move, replace(question, id=move.id)))
        self.assertEqual(answer.target_refs, ("q1",))
        msg = self.message(answer, "clarify")
        self.assertEqual(eligible_focus_refs(msg, self.peer), {"m1", "q1"})
        self.client.complete.side_effect = [summary("m1")]
        self.assertEqual(read_peer(self.client, self.peer, self.ctx.question, msg).focus_ref, "m1")
        self.assertIn("no thesis", self.client.complete.call_args.args[0]["messages"][0]["content"])
        other = self.message(self.send("distinguish", draft_args("Claim.", self.keys[0], None,
                                                                 include_question=False)),
                             "distinguish", reverse=True)
        access = MemoryAccess("u", "d", (self.actor, self.peer), "decentralized", 3,
                              (self.own, self.target, msg, other), explicit_targets=True)
        self.assertIn(msg.id, [c.message_id for c in target_candidates(access, self.peer)])
        for change in (dict(reason=""), dict(point=""), dict(endorse_response=True), dict(questions=[]),
                       dict(reason=self.keys[0]), dict(target_refs=["i1"]),
                       dict(questions=[dict(text="What?", addressed_to="user")])):
            with self.subTest(change=change), self.assertRaises(InvalidAnswer):
                self.send("clarify", args | change, focus="q1", cited=False)

    def test_changed_belief_requires_cited_graph_and_explicit_decision_even_when_clarifying(self):
        args = draft_args("$revision", self.keys[0], None, endorse=True)
        statement = "Only while choice remains possible."
        ans = self.send("clarify", args, statement=statement)
        self.assertEqual(ans.argument.thesis.text, statement)
        self.assertEqual(ans.endorsed_refs, ("t1",))
        args["draft"][1]["endorse"] = "unknown"
        with self.assertRaisesRegex(InvalidAnswer, "boolean endorsement"):
            self.send("clarify", args, statement=statement, retry=dict(draft=args["draft"]))
