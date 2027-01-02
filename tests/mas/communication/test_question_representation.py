import json
from dataclasses import asdict, replace

from symposion.domain.argument import Argument, ArgumentNode
from symposion.mas.communication.context import AgentContext
from symposion.mas.communication.messages import DebateMessage, build_inbox, validate_target_refs
from symposion.mas.config import DEFAULT_AGENTS, DebateConfig
from symposion.mas.deliberation.termination import TerminationPolicy
from symposion.mas.persistence.serialization import dumps, loads
from symposion.mas.runner import run_configured
from symposion.mas.runtime import prepare_agents, run_stage

from tests.fixtures.arguments import graph
from tests.fixtures.debates import draft_args, structured_call, structured_turn
from tests.fixtures.model import complete
from tests.fixtures.responses import response
from tests.fixtures.structured_exchange import StructuredExchangeTestCase


def opening(*addressees):
    data = graph(question=False)
    questions = [dict(id=f"q{i}", role="question", basis="application", text=f"Question {i}?",
                      citations=[], addressed_to=peer) for i, peer in enumerate(addressees, 1)]
    argument = Argument.from_dict(dict(data, nodes=[*data["nodes"], *questions]))
    return DebateMessage("1-epictetus", 1, "epictetus", ("epicurus",), "opening",
                         argument.render(), argument=argument, passage_ids=argument.passage_ids)


class QuestionRepresentationTests(StructuredExchangeTestCase):
    def test_questions_share_a_message_but_not_an_audience(self):
        message = opening("epicurus", "user", "all")
        self.assertEqual(loads(dumps(message), DebateMessage), message)
        self.assertEqual([q.addressed_to for q in message.argument.questions], ["epicurus", "user", "all"])
        self.assertIn("[q2] question/application → user: Question 2?", message.body)
        self.assertEqual(build_inbox("epicurus", [message], round_id=2), (message,))
        for other in ("user", "all", "mill", "epictetus"):
            self.assertFalse(build_inbox(other, [message], round_id=2))
        with self.assertRaisesRegex(ValueError, "premise, assumption or inference"):
            validate_target_refs(("q1",), message)

    def test_role_and_peer_validation_also_apply_to_stored_graphs(self):
        for peer in ("epictetus", "mill", "chair", "user ", "", None, ["epicurus"], 1):
            with self.subTest(peer=peer), self.assertRaises(ValueError):
                opening(peer)
        claim = graph()["nodes"][0]
        for value in ("", "user", None):
            with self.subTest(value=value), self.assertRaises(ValueError):
                ArgumentNode.from_dict(dict(claim, addressed_to=value))
        self.assertEqual(asdict(ArgumentNode.from_submission(dict(claim, addressed_to=""))), claim)
        with self.assertRaises(ValueError):
            AgentContext("Pain?", "epictetus", 1, "opening", question_peer_id="epictetus")

    def test_only_user_questions_are_offered_to_the_user_at_the_round_limit(self):
        policy = TerminationPolicy(max_rounds=2)
        for peers, expected in [(("epicurus", "all"), None), (("all", "user"), "Question 2?")]:
            message = replace(opening(*peers), round_id=2, id="2-epictetus",
                              kind="objection", target_message_id="1-epicurus", target_refs=("p1",))
            decision = policy.check(self.client, "Pain?", [message], None)
            self.assertEqual(decision.stop_reason, "max_rounds")
            self.assertEqual(decision.question_for_user, expected)
        self.client.complete.assert_not_called()

    def test_repeated_peer_questions_cannot_trigger_a_request_for_user_input(self):
        def model(request):
            result = complete(request)
            function = result["choices"][0]["message"]["tool_calls"][0]["function"]
            if function["name"] == "answer":
                args = json.loads(function["arguments"])
                for node in args.get("questions", []):
                    if node["addressed_to"] == "user":
                        node["addressed_to"] = "all"
                function["arguments"] = json.dumps(args)
            return result

        self.client.complete.side_effect = model
        config = DebateConfig.for_launch("Pain?", DEFAULT_AGENTS, dict(live=True, dynamic_termination=True))
        events = run_configured(config, self.roster, self.client)
        self.assertEqual(events[-1].termination.stop_reason, "max_rounds")
        self.assertIsNone(events[-1].termination.question_for_user)
        self.assertIn("Invalid question references", events[5].termination.error)
        requests = [call.args[0] for call in self.client.complete.call_args_list]
        progress = next(r for r in requests if r["tools"][0]["function"]["name"] == "assess_progress")
        self.assertEqual(progress["tools"][0]["function"]["parameters"]["properties"]["question_refs"]["maxItems"], 0)
        reading = next(r for r in requests if r["tools"][0]["function"]["name"] == "read_peer")
        peer = json.loads(reading["messages"][-1]["content"])
        question, = (n for n in peer["argument"]["nodes"] if n["role"] == "question")
        self.assertEqual(question["addressed_to"], peer["reader_id"])
        focus = reading["tools"][0]["function"]["parameters"]["properties"]["focus_ref"]
        self.assertIn("q1", focus["enum"])

    def _opening_stage(self, *answers, peer="epicurus"):
        (agent, actions), _ = prepare_agents("Pain?", self.roster, self.client, structured=True)
        context = AgentContext("Pain?", "epictetus", 1, "opening", question_peer_id=peer)
        self.client.complete.side_effect = [*structured_turn(self.keys[0], "Opening")[:2], *answers]
        return run_stage(agent, actions, context)

    def test_old_protocol_rejects_unexpected_addressing_before_publication(self):
        key = self.keys[0]
        result = self._opening_stage(structured_call("Unexpected", key, addressed_to="unknown"),
                                     structured_call("Original format", key), peer=None)
        self.assertIsNone(result.error)
        self.assertEqual(result.metrics["correction_count"], 1)
        self.assertNotIn("addressed_to", asdict(result.answer.argument.questions[0]))

    def test_missing_audience_gets_one_correction_with_the_same_participants(self):
        key = self.keys[0]
        missing = draft_args("Missing", key)
        del missing["questions"][0]["addressed_to"]
        questions = [dict(missing["questions"][0], addressed_to="user")]
        result = self._opening_stage(response("answer", **missing), response("answer", questions=questions))
        self.assertIsNone(result.error)
        self.assertEqual(result.answer.argument.questions[0].addressed_to, "user")
        self.assertEqual(result.answer.argument.thesis.text, "Missing")
        self.assertEqual(result.metrics["correction_scope"], "questions")
        self.assertEqual(result.metrics["correction_reasons"],
                         ["Invalid structured argument: Each question requires addressed_to"])
        self.assertEqual(self.client.complete.call_count, 4)
        for index, call in enumerate(self.client.complete.call_args_list[-2:]):
            answer = next(t["function"] for t in call.args[0]["tools"] if t["function"]["name"] == "answer")
            fields = answer["parameters"]["properties"]
            if index == 0:
                for branch in fields["draft"]["items"]["anyOf"]:
                    self.assertNotIn("addressed_to", branch["properties"])
            else:
                self.assertEqual(set(fields), {"questions"})
            node = fields["questions"]["items"]
            self.assertIn("addressed_to", node["required"])
            self.assertCountEqual(node["properties"]["addressed_to"]["enum"], ["epicurus", "user", "all"])

    def test_draft_repair_preserves_the_question_schema_and_validation(self):
        key = self.keys[0]
        for audience in ("all", "epictetus", "mill"):
            with self.subTest(audience=audience):
                repair = response("answer", questions=draft_args("Repaired", key, addressed_to=audience)["questions"])
                result = self._opening_stage(response("answer", **draft_args("Invalid", key, addressed_to="")), repair)
                retry = self.client.complete.call_args.args[0]["tools"][0]["function"]["parameters"]
                schema = retry["properties"]["questions"]["items"]
                self.assertIn("addressed_to", schema["required"])
                self.assertEqual(result.metrics["correction_count"], 1)
                if audience == "all":
                    self.assertIsNone(result.error)
                    self.assertEqual(result.answer.argument.questions[0].addressed_to, "all")
                else:
                    self.assertIsNone(result.answer)
                    self.assertIn("must name a peer", result.error)
