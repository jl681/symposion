from symposion.domain.argument import Argument
from symposion.mas.communication.context import AgentContext
from symposion.mas.communication.messages import DebateMessage
from symposion.mas.runtime import prepare_agents, run_stage
from tests.fixtures.arguments import graph
from tests.fixtures.debates import choose, draft_args, structured_turn, summary
from tests.fixtures.responses import response
from tests.fixtures.structured_exchange import StructuredExchangeTestCase


def opening(audience):
    data = graph()
    data["nodes"][-1].update(id="x7", addressed_to=audience)
    argument = Argument.from_dict(data)
    return DebateMessage("1-epictetus", 1, "epictetus", ("epicurus",), "opening",
                         argument.render(), argument=argument, passage_ids=argument.passage_ids)


class QuestionActTests(StructuredExchangeTestCase):
    def _answer(self, audience=None, *, ref="x7"):
        return response("answer", **draft_args("Pain can outweigh pleasure.", self.keys[1], (ref,),
                                               include_question=audience is not None, addressed_to=audience))

    def _respond(self, acts, *answers, ref="x7", audience="epicurus"):
        _, (agent, actions) = prepare_agents("Pain?", self.roster, self.client, structured=True)
        self.client.complete.side_effect = structured_turn(self.keys[1], "Initial view")
        initial = run_stage(agent, actions, AgentContext("Pain?", "epicurus", 1, "opening"))
        self.assertIsNone(initial.error)
        self.client.complete.reset_mock()
        context = AgentContext("Pain?", "epicurus", 2, "response", (opening(audience),),
                               question_peer_id="epictetus")
        calls = [summary(ref), *(choose(act) for act in acts)]
        if answers:
            calls.extend(structured_turn(self.keys[1], "Response")[:2])
            calls.extend(answers)
        self.client.complete.side_effect = calls
        return run_stage(agent, actions, context, peer_understanding=True, dialogue_acts=True)

    def _requests(self):
        return [call.args[0] for call in self.client.complete.call_args_list]

    def test_a_question_limits_act_selection_without_forcing_a_new_question(self):
        for act, audience in (("answer_question", "epicurus"), ("defer", "all")):
            with self.subTest(act=act):
                result = self._respond([act], self._answer(), audience=audience)
                self.assertIsNone(result.error)
                self.assertEqual(result.decision.act, act)
                self.assertEqual(result.answer.target_refs, ("x7",))
                self.assertFalse(result.answer.argument.questions)
                self.assertEqual(result.metrics["llm_calls"], 5)
                _, choice, *actions = self._requests()
                fields = choice["tools"][0]["function"]["parameters"]["properties"]
                self.assertEqual(fields["act"]["enum"], ["answer_question", "clarify", "defer"])
                for request in actions:
                    instructions = request["messages"][0]["content"]
                    self.assertIn("selected dialogue act " + act, instructions)
                    self.assertIn("follow-up question is optional", instructions)
                    self.assertNotIn("Ask one clarifying question", instructions)
                    self.assertNotIn("Include a focused question node", instructions)

    def test_incompatible_choices_are_retried_once_before_retrieval(self):
        result = self._respond(["object", "answer_question"], self._answer())
        self.assertIsNone(result.error)
        self.assertEqual(result.metrics["dialogue_act"]["llm_calls"], 2)
        self.assertEqual(self._requests()[1]["tools"], self._requests()[2]["tools"])
        result = self._respond(["answer_question", "defer"], ref="p1")
        self.assertIsNone(result.answer)
        self.assertIn("Dialogue act selection failed twice", result.error)
        self.assertEqual(result.metrics["actions"], [])
        fields = self._requests()[1]["tools"][0]["function"]["parameters"]["properties"]
        self.assertEqual(fields["act"]["enum"], [
            "agree", "object", "clarify", "distinguish", "request_evidence", "concede", "revise"])

    def test_clarification_must_ask_the_original_speaker(self):
        def repair(audience):
            return response("answer", questions=draft_args("Pain?", self.keys[1], addressed_to=audience)["questions"])

        for audience in (None, "all", "user"):
            with self.subTest(audience=audience):
                result = self._respond(["clarify"], self._answer(audience), repair("epictetus"))
                self.assertIsNone(result.error)
                self.assertEqual(result.metrics["correction_count"], 1)
                self.assertEqual(result.metrics["dialogue_act"]["llm_calls"], 1)
                self.assertEqual(result.answer.argument.questions[0].addressed_to, "epictetus")
                retry = self._requests()[-1]
                self.assertEqual(retry["tools"][0]["function"]["parameters"]["required"], ["questions"])
                self.assertIn('addressed_to="epictetus"', retry["messages"][0]["content"])
        failed = self._respond(["clarify"], self._answer("user"), repair("all"))
        self.assertIsNone(failed.answer)
        self.assertIn("original questioner", failed.error)

    def test_draft_repairs_preserve_the_act_and_optional_follow_up(self):
        wrong_ref = self._answer(ref="p1")
        wrong_graph = response("answer", draft=[], target_refs=["x7"], questions=[])
        repair = response("answer", draft=draft_args("Pain can outweigh pleasure.", self.keys[1])["draft"])
        for act, invalid, fixed in (("answer_question", wrong_ref, self._answer()), ("defer", wrong_graph, repair)):
            with self.subTest(act=act):
                result = self._respond([act], invalid, fixed)
                self.assertIsNone(result.error)
                self.assertTrue(result.metrics["recovered"])
                self.assertEqual(result.answer.target_refs, ("x7",))
                self.assertEqual(result.metrics["peer_understanding"]["llm_calls"], 1)
                self.assertEqual(result.metrics["dialogue_act"]["llm_calls"], 1)
                retry = self._requests()[-1]
                fields = retry["tools"][0]["function"]["parameters"]["properties"]
                self.assertNotIn("target_refs", fields)
                self.assertNotIn("target_refs", retry["messages"][0]["content"])
                if act == "defer":
                    self.assertEqual(set(fields), {"draft"})
                    self.assertEqual(result.metrics["correction_scope"], "draft")
                else:
                    self.assertEqual(set(fields), {"draft", "questions"})
                    self.assertNotIn("minItems", fields["questions"])
                    self.assertEqual(result.metrics["correction_scope"], "full")
                self.assertNotIn("Include at least one question", retry["messages"][0]["content"])
                self.assertIn("follow-up question is optional", retry["messages"][0]["content"])
