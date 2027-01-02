"""Exercise act-specific generation with the primary debate configuration."""

import json
from dataclasses import asdict, replace
from functools import partial

from symposion.domain.argument import Argument
from symposion.mas.config import DEFAULT_AGENTS, QUESTION, DebateConfig
from symposion.mas.runner import run_configured
from tests.fixtures.debates import choose
from tests.fixtures.model import CLAIM, complete
from tests.fixtures.questions import focus_question
from tests.fixtures.responses import response
from tests.fixtures.structured_exchange import StructuredExchangeTestCase


def short_reply(request):
    fn = request["tools"][0]["function"]
    return fn["name"] == "answer" and "point" in fn["parameters"]["properties"]


class ActResponseTests(StructuredExchangeTestCase):
    def debate(self, responder, *, legacy=False):
        config = DebateConfig.for_launch(QUESTION, DEFAULT_AGENTS, dict(live=True))
        self.client.complete.side_effect = responder
        if legacy:
            config = replace(config, act_responses=False)
        return run_configured(config, self.roster, self.client)

    def test_request_for_evidence_targets_peer_without_reading_a_book(self):
        def request_evidence(request):
            if request["tools"][0]["function"]["name"] == "select_act":
                return choose("request_evidence")
            return complete(request)

        events = self.debate(request_evidence)
        self.assertEqual(len(events), 6)
        for event in events[:2]:
            self.assertEqual(event.result.metrics["actions"], ["search", "read", "answer"])
        replies = [c.args[0] for c in self.client.complete.call_args_list if short_reply(c.args[0])]
        readings = [c.args[0] for c in self.client.complete.call_args_list
                    if c.args[0]["tools"][0]["function"]["name"] == "read_peer"]
        self.assertIn("restatement of your earlier point", readings[-1]["messages"][0]["content"])
        for event, request in zip(events[2:], replies, strict=True):
            message = event.message
            self.assertEqual(event.result.metrics["actions"], ["answer"])
            self.assertEqual(event.result.metrics["response_mode"], "dialogue")
            self.assertTrue(message.argument.dialogue_only)
            self.assertEqual(message.target_refs, ("p1",))
            self.assertEqual(message.argument.questions[0].addressed_to, message.recipient_ids[0])
            self.assertFalse(message.passage_ids)
            self.assertEqual(len(request["tools"]), 1)
            fields = request["tools"][0]["function"]["parameters"]["properties"]
            self.assertEqual(set(fields), {"point", "response", "reason", "endorse_response", "questions"})
            questions = fields["questions"]
            self.assertEqual((questions["minItems"], questions["maxItems"]), (1, 1))
            self.assertEqual(questions["items"]["properties"]["addressed_to"]["enum"],
                             list(message.recipient_ids))
            self.assertEqual(set(questions["items"]["required"]), {"text", "addressed_to"})
            self.assertFalse(questions["items"]["additionalProperties"])
            data = json.loads(request["messages"][-1]["content"])
            self.assertEqual(data["steps_left"], 1)
            self.assertEqual(data["target_message_id"], message.target_message_id)
            self.assertEqual(data["citable_passage_ids"], [])
            self.assertEqual(data["goal_check"]["pending"], ["answer"])
            self.assertNotIn("Search ", request["messages"][0]["content"])
        with self.assertRaisesRegex(ValueError, "cited argument"):
            replace(message, act="object")
        with self.assertRaisesRegex(ValueError, "cannot submit dialogue"):
            Argument.from_submission(json.loads(json.dumps(asdict(message.argument))))

    def test_defer_can_omit_question_while_peer_answer_still_requires_evidence(self):
        events = self.debate(partial(focus_question, follow_up=False))
        answer, deferred = events[2:4]
        self.assertEqual(answer.message.act, "answer_question")
        self.assertTrue(answer.message.passage_ids)
        self.assertFalse(answer.message.argument.questions)
        self.assertEqual(deferred.message.act, "defer")
        self.assertEqual(deferred.message.target_refs, ("q1",))
        self.assertFalse(deferred.message.argument.questions)
        self.assertEqual(deferred.result.metrics["actions"], ["answer"])
        request = next(c.args[0] for c in self.client.complete.call_args_list if short_reply(c.args[0]))
        questions = request["tools"][0]["function"]["parameters"]["properties"]["questions"]
        self.assertEqual((questions["minItems"], questions["maxItems"]), (0, 1))
        self.assertNotIn("", questions["items"]["properties"]["addressed_to"]["enum"])

    def test_short_reply_rejects_ineligible_questions_and_non_boolean_endorsements(self):
        def malformed(request):
            if request["tools"][0]["function"]["name"] == "select_act":
                return choose("request_evidence")
            if "repair" in json.loads(request["messages"][-1]["content"]):
                self.assertEqual(request["tools"][0]["function"]["parameters"]["required"], list(change))
                return response("answer", **change)
            result = complete(request)
            if short_reply(request):
                fn = result["choices"][0]["message"]["tool_calls"][0]["function"]
                args = json.loads(fn["arguments"])
                fn["arguments"] = json.dumps(dict(args, **change))
            return result

        question = dict(text="Which source?", addressed_to="epicurus")
        for change in (dict(questions=[]), dict(questions=[question, question]),
                       dict(questions=[dict(question, addressed_to="user")]),
                       dict(questions=[dict(question, endorse=True)]),
                       dict(questions=[dict(question, text="$revision")]),
                       dict(endorse_response=1), dict(endorse_response="true")):
            with self.subTest(change=change):
                event = self.debate(malformed)[2]
                self.assertIsNone(event.message)
                self.assertEqual(event.result.metrics["correction_count"], 1)
                self.assertEqual(event.result.metrics["correction_scope"], next(iter(change)))

    def test_short_repair_preserves_the_response_and_peer_without_an_extra_read(self):
        def reply(request):
            if request["tools"][0]["function"]["name"] == "select_act":
                return choose("request_evidence")
            if short_reply(request):
                questions = request["tools"][0]["function"]["parameters"]["properties"]["questions"]
                peer, = questions["items"]["properties"]["addressed_to"]["enum"]
                first = dict(point="A claim about pain.", response="I need the source.",
                             reason="A distinction needs support.", endorse_response=True,
                             questions=[dict(text="What passage?", addressed_to=peer)])
                del first[field]
                return response("answer", **first)
            context = json.loads(request["messages"][-1]["content"])
            if "repair" in context:
                schema = request["tools"][0]["function"]["parameters"]
                self.assertEqual(schema["required"], [field])
                if field == "questions":
                    question = schema["properties"]["questions"]
                    self.assertEqual((question["minItems"], question["maxItems"]), (1, 1))
                    peer, = question["items"]["properties"]["addressed_to"]["enum"]
                    return response("answer", questions=[dict(text="Which source?", addressed_to=peer)])
                return response("answer", endorse_response=True)
            return complete(request)

        for field in ("questions", "endorse_response"):
            with self.subTest(field=field):
                events = self.debate(reply)
                self.assertEqual(len(events), 6)
                event = events[2]
                self.assertTrue(event.result.metrics["recovered"])
                self.assertEqual(event.result.metrics["correction_scope"], field)
                self.assertEqual(event.result.metrics["actions"], ["answer"])
                self.assertEqual(event.message.argument.thesis.text, "I need the source.")
                self.assertEqual(event.message.endorsed_refs, ("t1",))
                self.assertEqual(event.message.argument.questions[0].addressed_to, "epicurus")

    def test_public_belief_change_requires_a_reading_even_for_clarification(self):
        def narrow(request):
            fn = request["tools"][0]["function"]
            if fn["name"] == "revise_belief":
                belief = fn["parameters"]["properties"]["belief_id"]["enum"][0]
                return response("revise_belief", belief_id=belief, operation="narrow",
                                statement=CLAIM, reason="The peer limited the scope.")
            return complete(request)

        events = self.debate(narrow)
        for event in events[2:4]:
            self.assertEqual(event.message.act, "clarify")
            self.assertEqual(event.result.metrics["response_mode"], "corpus")
            self.assertIn("read", event.result.metrics["actions"])
            self.assertTrue(event.message.passage_ids)
            self.assertEqual(event.result.revision.output_node(event.message.argument).text, CLAIM)

    def test_legacy_clarification_keeps_the_cited_answer_contract(self):
        events = self.debate(complete, legacy=True)
        self.assertEqual(len(events), 6)
        for event in events[2:]:
            self.assertEqual(event.message.act, "clarify")
            self.assertTrue(event.message.passage_ids)
            self.assertIn("read", event.result.metrics["actions"])

    def test_invalid_dialogue_response_gets_one_repair_using_the_same_schema(self):
        attempts = []

        def corrupt(request):
            result = complete(request)
            if short_reply(request):
                attempts.append(request)
                if len(attempts) == 1:
                    fn = result["choices"][0]["message"]["tool_calls"][0]["function"]
                    fn["arguments"] = json.dumps(dict(json.loads(fn["arguments"]), citations=["fake"]))
            return result

        event = self.debate(corrupt)[2]
        self.assertEqual(attempts[0]["tools"], attempts[1]["tools"])
        self.assertTrue(event.result.metrics["recovered"])
        self.assertEqual(event.result.metrics["correction_count"], 1)
        self.assertEqual(event.result.metrics["actions"], ["answer"])
        self.assertEqual(event.message.target_refs, ("p1",))

    def test_persistent_inline_passage_references_block_publication(self):
        def cite(request):
            result = complete(request)
            if short_reply(request):
                fn = result["choices"][0]["message"]["tool_calls"][0]["function"]
                fn["arguments"] = json.dumps(dict(json.loads(fn["arguments"]), reason="See epictetus_epicench_s9."))
            return result

        events = self.debate(cite)
        self.assertEqual(len(events), 4)
        for event in events[2:]:
            self.assertIsNone(event.message)
            self.assertEqual(event.result.metrics["correction_count"], 1)
            self.assertIn("without passage references", event.result.error)
