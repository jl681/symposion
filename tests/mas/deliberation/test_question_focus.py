import json
from dataclasses import replace

from symposion.domain.argument import Argument
from symposion.mas.communication.context import AgentContext
from symposion.mas.communication.messages import (
    DebateMessage, build_inbox, eligible_focus_refs, validate_target_refs,
)
from symposion.mas.deliberation.understanding import read_peer
from symposion.mas.runtime import prepare_agents, run_stage
from tests.fixtures.arguments import graph
from tests.fixtures.debates import draft_args, structured_turn, summary
from tests.fixtures.responses import response
from tests.fixtures.structured_exchange import StructuredExchangeTestCase


def opening(*recipients):
    data = graph()
    data["nodes"] = list(data["nodes"])
    # Keep q1 unmarked. A node's role and audience determine eligibility, not its ID.
    for ref, audience in (("x2", "epicurus"), ("q3", "user"), ("q4", "all")):
        data["nodes"].append(dict(id=ref, role="question", basis="application",
                                  text=f"Question for {audience}?", citations=[], addressed_to=audience))
    argument = Argument.from_dict(data)
    return DebateMessage("1-epictetus", 1, "epictetus", recipients, "opening", argument.render(),
                         argument=argument, passage_ids=argument.passage_ids)


class QuestionFocusTests(StructuredExchangeTestCase):
    def test_audience_limits_focus_within_the_delivered_graph(self):
        target = opening("epicurus", "mill")
        self.assertEqual(eligible_focus_refs(target, "epicurus"), {"p1", "i1", "x2", "q4"})
        self.assertEqual(eligible_focus_refs(target, "mill"), {"p1", "i1", "q4"})
        for reader, ref in (("epicurus", "x2"), ("mill", "q4"), ("epicurus", "i1")):
            with self.subTest(reader=reader, ref=ref):
                self.client.complete.return_value = summary(ref)
                reading = read_peer(self.client, reader, "Pain?", target)
                self.assertEqual(reading.focuses_question(target), ref != "i1")
                request = self.client.complete.call_args.args[0]
                fields = request["tools"][0]["function"]["parameters"]["properties"]
                self.assertEqual(fields["focus_ref"]["enum"], sorted(eligible_focus_refs(target, reader)))
                self.assertIn("what the sender is asking", fields["reason"]["description"])
                self.assertIn("Prefer a question", request["messages"][0]["content"])
        self.assertEqual(self.client.complete.call_count, 3)

    def test_invalid_selection_gets_one_retry_with_the_same_eligible_ids(self):
        target = opening("epicurus", "mill")
        for ref in ("t1", "q1", "x2", "q3", "q9"):
            with self.subTest(ref=ref):
                self.client.complete.reset_mock()
                self.client.complete.side_effect = [summary(ref), summary("p1")]
                reading = read_peer(self.client, "mill", "Pain?", target)
                self.assertEqual(reading.focus_ref, "p1")
                first, retry = self.client.complete.call_args_list
                self.assertEqual(first.args[0]["tools"], retry.args[0]["tools"])
        self.client.complete.side_effect = [summary("q3"), summary("q3")]
        with self.assertRaisesRegex(ValueError, "after two attempts"):
            read_peer(self.client, "epicurus", "Pain?", target)

    def test_open_question_does_not_extend_delivery(self):
        target = opening("epicurus")
        with self.assertRaises(ValueError):
            read_peer(self.client, "mill", "Pain?", target)
        self.client.complete.assert_not_called()
        with self.assertRaises(ValueError):
            validate_target_refs(("q4",), target, reader_id="mill")

    def test_inbox_checks_the_respondent_and_exactly_one_question_target(self):
        target = opening("epicurus", "mill")
        argument = Argument.from_dict(graph())
        reply = replace(target, id="2-epicurus", round_id=2, kind="objection",
                        sender_id="epicurus", recipient_ids=("epictetus",),
                        argument=argument, body=argument.render(), target_message_id=target.id,
                        target_refs=("x2",))
        self.assertEqual(build_inbox("epictetus", (target, reply), round_id=3), (reply,))
        for change in (dict(sender_id="mill"), dict(target_refs=("x2", "p1")), dict(target_refs=("q3",))):
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, "inaccessible"):
                build_inbox("epictetus", (target, replace(reply, **change)), round_id=3)

    def _respond(self, *refs, peer_understanding=True):
        _, (agent, actions) = prepare_agents("Pain?", self.roster, self.client, structured=True)
        context = AgentContext("Pain?", "epicurus", 2, "objection", (opening("epicurus"),),
                               question_peer_id="epictetus")
        key = self.keys[1]
        calls = [summary("x2")] if peer_understanding else []
        calls.extend(structured_turn(key, "Response")[:2])
        calls.extend(response("answer", **draft_args("Response", key, (ref,), addressed_to="all")) for ref in refs)
        self.client.complete.side_effect = calls
        return run_stage(agent, actions, context, peer_understanding=peer_understanding)

    def test_response_and_correction_are_bound_to_the_same_peer_question(self):
        result = self._respond("p1", "x2")
        self.assertIsNone(result.error)
        self.assertEqual(result.answer.target_refs, ("x2",))
        self.assertTrue(result.metrics["recovered"])
        self.assertEqual(result.metrics["peer_understanding"]["llm_calls"], 1)
        for call in self.client.complete.call_args_list[-2:]:
            request = call.args[0]
            prompt = request["messages"][0]["content"]
            self.assertIn("Address the selected peer question", prompt)
            self.assertNotIn("Point target_refs to a specific premise", prompt)
            context = json.loads(request["messages"][-1]["content"])
            self.assertEqual(context["peer_reading"]["focus_ref"], "x2")
            answer = next(t["function"] for t in request["tools"] if t["function"]["name"] == "answer")
            self.assertNotIn("target_refs", answer["parameters"]["properties"])
            self.assertNotIn("target_refs", answer["parameters"]["required"])
            self.assertNotIn("target_refs", prompt)

    def test_without_a_peer_reading_the_existing_response_rule_still_applies(self):
        result = self._respond("x2", "p1", peer_understanding=False)
        self.assertIsNone(result.error)
        self.assertTrue(result.metrics["recovered"])
        self.assertEqual(result.answer.target_refs, ("p1",))
        retry = self.client.complete.call_args.args[0]
        refs = retry["tools"][0]["function"]["parameters"]["properties"]["target_refs"]
        self.assertEqual(refs["items"]["enum"], ["i1", "p1"])
