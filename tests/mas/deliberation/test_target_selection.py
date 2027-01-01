import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import replace
from io import StringIO
from unittest.mock import Mock

from symposion.domain.argument import Argument
from symposion.domain.profile import EPICURUS_PROFILE, MILL_PROFILE
from symposion.instrumentation import Meter
from symposion.mas.deliberation.targets import TargetSelection, select_target
from symposion.mas.deliberation.understanding import read_peer
from symposion.mas.memory.ownership import MemoryAccess
from symposion.models.client import ModelClient
from tests.fixtures.debates import summary
from tests.fixtures.questions import publication
from tests.fixtures.responses import response


def pick(key, reason="Revisit the definition of happiness.", **extra):
    result = response("select_target", target_message_id=key, reason=reason, **extra)
    result["usage"] = dict(prompt_tokens=50, completion_tokens=10)
    return result


class TargetSelectionTests(unittest.TestCase):
    def setUp(self):
        self.client = Mock(model="fixture")
        self.client.prepare.side_effect = ModelClient("deepseek", "fixture", "").prepare
        self.metrics = {}
        self.out, self.err = StringIO(), StringIO()
        for stream in (redirect_stdout(self.out), redirect_stderr(self.err)):
            stream.__enter__()
            self.addCleanup(stream.__exit__, None, None, None)
        peer = publication("epictetus", ("epicurus",), questions=(
            ("q1", "epicurus"), ("q2", "user"), ("q3", None)))
        own = publication("epicurus", ("epictetus",))
        earlier = publication("epicurus", ("epictetus",), target=(peer, "q1"), act="answer_question")
        latest = publication("epictetus", ("epicurus",), target=(own, "p1"),
                             act="object", questions=(("q1", "all"),))
        self.access = MemoryAccess("local", "pain", ("epictetus", "epicurus"), "decentralized",
                                   3, (peer, own, earlier, latest))

    def choose(self, access=None, **kwargs):
        return select_target(self.client, EPICURUS_PROFILE, "Can virtue suffice?",
                             access or self.access, metrics=self.metrics, **kwargs)

    def test_opening_and_only_candidate_require_no_model(self):
        self.assertIsNone(self.choose(replace(self.access, next_round=1, completed=())))
        self.assertEqual(self.metrics, {})
        one = replace(self.access, next_round=2, completed=self.access.completed[:2])
        choice = self.choose(one)
        self.assertIs(choice.resolve(one, "epicurus"), one.completed[0])
        self.assertEqual(self.metrics["target_selection"]["llm_calls"], 0)
        self.assertEqual(self.metrics["target_selection"]["candidate_count"], 1)
        self.client.complete.assert_not_called()

    def test_missing_or_unauthorized_candidates_fail_before_request(self):
        with self.assertRaisesRegex(ValueError, "No eligible"):
            self.choose(replace(self.access, completed=(self.access.completed[1],)))
        with self.assertRaisesRegex(ValueError, "direct debate speaker"):
            select_target(self.client, MILL_PROFILE, "Pain?", self.access)
        self.client.complete.assert_not_called()

    def test_model_can_revisit_an_answered_message_or_choose_the_latest_one(self):
        self.client.complete.side_effect = [pick("1-epictetus"), pick("2-epictetus")]
        for key in ("1-epictetus", "2-epictetus"):
            choice = self.choose()
            self.assertEqual(choice.target_message_id, key)
            self.assertEqual(self.metrics["target_selection"]["llm_calls"], 1)
        self.assertEqual(self.client.complete.call_count, 2)
        request = self.client.complete.call_args.args[0]
        self.assertEqual(request["tool_choice"], "required")
        self.assertFalse(request["parallel_tool_calls"])
        schema, = request["tools"]
        self.assertEqual(schema["function"]["name"], "select_target")
        params = schema["function"]["parameters"]
        self.assertEqual(set(params["required"]), {"target_message_id", "reason"})
        self.assertFalse(params["additionalProperties"])
        self.assertEqual(params["properties"]["target_message_id"]["enum"],
                         ["1-epictetus", "2-epictetus"])
        system, data = request["messages"]
        self.assertIn(EPICURUS_PROFILE.prompt(), system["content"])
        payload = json.loads(data["content"])
        self.assertEqual(payload["reader_id"], "epicurus")
        self.assertEqual(payload["own_latest_thesis"], self.access.completed[2].argument.thesis.text)
        self.assertEqual(payload["own_replies"], [dict(message_id="2-epicurus", reply_to="1-epictetus",
                                                       refs=["q1"], act="answer_question")])
        first, last = payload["candidates"]
        self.assertEqual([(q["ref_id"], q["status"]) for q in first["questions"]], [("q1", "answered")])
        self.assertEqual(last["questions"][0]["status"], "unanswered")
        self.assertEqual(last["reply_to"], "1-epicurus")
        self.assertNotIn("target_message_id", last)
        for key in ("body", "argument", "passage_ids", "reason"):
            self.assertNotIn(key, first)

    def test_hidden_message_never_enters_the_request_or_resolves(self):
        hidden = publication("mill", ("epictetus",), questions=(("q1", "all"),))
        access = replace(self.access, agents=(*self.access.agents, "mill"),
                         completed=(hidden, *reversed(self.access.completed)))
        self.client.complete.side_effect = [pick("1-mill"), pick("1-epictetus")]
        self.assertEqual(self.choose(access).target_message_id, "1-epictetus")
        for call in self.client.complete.call_args_list:
            self.assertNotIn("1-mill", json.dumps(call.args[0]))

    def test_reader_gets_the_selected_graph_and_chooses_its_own_focus(self):
        self.client.complete.side_effect = [pick("1-epictetus", "Private choice"), summary("q1")]
        choice = self.choose()
        target = choice.resolve(self.access, "epicurus")
        reading = read_peer(self.client, "epicurus", "Can virtue suffice?", target)
        self.assertEqual((reading.message_id, reading.focus_ref), ("1-epictetus", "q1"))
        request = self.client.complete.call_args.args[0]
        payload = json.loads(request["messages"][1]["content"])
        self.assertEqual(payload["message_id"], target.id)
        self.assertEqual(Argument.from_dict(payload["argument"]), self.access.completed[0].argument)
        self.assertNotIn("Private choice", json.dumps(request))
        self.assertEqual(self.metrics["target_selection"]["llm_calls"], 1)

    def test_invalid_calls_retry_once_without_rerouting_or_exposing_private_output(self):
        duplicate = pick("1-epictetus")
        duplicate["choices"][0]["message"]["tool_calls"] *= 2
        truncated = pick("1-epictetus")
        truncated["choices"][0]["finish_reason"] = "length"
        for bad in (duplicate, truncated, {}, response("read_peer", focus_ref="q1"),
                    pick("1-epicurus"), pick("q1"), pick("3-epictetus"), pick(["1-epictetus"]),
                    pick("1-epictetus", " "), pick("1-epictetus", focus_ref="q1")):
            with self.subTest(bad=bad):
                self.client.complete.side_effect = [bad, pick("missing", "private rejected reason")]
                with self.assertRaisesRegex(ValueError, "Target selection failed twice") as error:
                    self.choose(trace=True)
                report = self.metrics["target_selection"]
                self.assertEqual(report["llm_calls"], 2)
                self.assertFalse(report["valid"])
                self.assertNotIn("private rejected reason", str(error.exception))
        self.assertNotIn("private rejected reason", self.out.getvalue() + self.err.getvalue())

    def test_correction_keeps_candidates_and_costs_in_the_same_stage(self):
        self.client = Meter(self.client, agent_id="epicurus", stage="response")
        model = self.client.client
        model.complete.side_effect = [pick("q1", "private invalid"), pick("1-epictetus", "private valid")]
        self.assertEqual(self.choose(trace=True), TargetSelection("1-epictetus", "private valid"))
        first, second = (call.args[0] for call in model.complete.call_args_list)
        self.assertEqual(first["tools"], second["tools"])
        self.assertEqual(first["messages"][1], second["messages"][1])
        self.assertNotEqual(first["messages"][0], second["messages"][0])
        report = self.metrics["target_selection"]
        self.assertEqual((report["stage"], report["candidate_count"], report["valid"]),
                         ("target_selection", 2, True))
        for usage in (report, self.client.report()):
            self.assertEqual((usage["llm_calls"], usage["input_tokens"], usage["output_tokens"]),
                             (2, 100, 20))
        self.assertNotIn("private invalid", json.dumps(second))
        self.assertNotIn("private valid", self.out.getvalue() + self.err.getvalue() + str(report))

    def test_transport_failure_is_metered_without_an_output_retry(self):
        self.client.complete.side_effect = OSError("offline")
        with self.assertRaises(OSError):
            self.choose()
        report = self.metrics["target_selection"]
        self.assertEqual((report["llm_calls"], report["request_errors"], report["valid"]), (1, 1, False))
