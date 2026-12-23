import json
import unittest
from contextlib import redirect_stdout, redirect_stderr
from dataclasses import asdict
from io import StringIO
from unittest.mock import Mock

from examples.peer_understanding import cases
from symposion.agent.profile import EPICTETUS_PROFILE, EPICURUS_PROFILE
from symposion.knowledge.corpus import Corpus
from symposion.mas.decentralized import run_decentralized
from symposion.mas.independent import Participant
from symposion.mas.understanding import read_peer
from symposion.paths import PACKAGE
from tests.test_llm_policy import response
from tests.test_structured_exchange import structured_turn, structured_call


def summary(ref="p1", reason="Private assessment"):
    result = response("read_peer", focus_ref=ref, thesis="Reported thesis", reason=reason,
                      qualifications="", uncertainty="")
    result["usage"] = dict(prompt_tokens=10, completion_tokens=5)
    return result


class PeerUnderstandingTests(unittest.TestCase):
    def setUp(self):
        self.client = Mock(model="fixture")
        self.roster = [Participant(p, Corpus(PACKAGE / "data" / p.agent_id))
                       for p in (EPICTETUS_PROFILE, EPICURUS_PROFILE)]
        self.a, self.b = [p.corpus.search("pain")[0].id for p in self.roster]
        self.openings = structured_turn(self.a, "A") + structured_turn(self.b, "B")

    def exchange(self, turns):
        self.client.complete.side_effect = turns
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            return run_decentralized("Pain?", self.roster, self.client, structured=True,
                                     peer_understanding=True)

    def test_private_reading_is_reused_and_metered_once(self):
        turns = self.openings.copy()
        for i, key in enumerate([self.a, self.b] * 2):
            turns.append(summary(reason=f"Private-{i}"))
            turns.extend(structured_turn(key, "Public answer", ("p1",)))
        events = self.exchange(turns)
        self.assertEqual(len(events), 6)
        self.assertEqual(self.client.complete.call_count, 22)
        self.assertIsNone(events[0].result.reading)
        for i, event in enumerate(events[2:]):
            metrics = event.result.metrics
            self.assertEqual(metrics["llm_calls"], 4)
            self.assertEqual(metrics["peer_understanding"]["llm_calls"], 1)
            self.assertEqual(metrics["input_tokens"], 22)
            self.assertNotIn("Private-", str(asdict(event.message)))
            start = 6 + i * 4
            calls = self.client.complete.call_args_list[start:start + 4]
            self.assertEqual(len(calls[0].args[0]["messages"]), 2)
            self.assertNotIn("Private-", str(calls[0]))
            for call in calls[1:]:
                context = json.loads(call.args[0]["messages"][-1]["content"])
                self.assertEqual(context["peer_reading"]["reason"], f"Private-{i}")
                self.assertEqual(context["peer_reading"]["message_id"], event.message.target_message_id)
                self.assertNotIn("Private-", str(context["inbox"]))

    def test_response_cannot_switch_to_another_valid_target(self):
        turns = self.openings + [summary()] + structured_turn(self.a, "Wrong", ("i1",))
        turns += [structured_call("Fixed", self.a, ("p1",)), summary("q1"), summary("q1")]
        events = self.exchange(turns)
        self.assertTrue(events[2].result.metrics["recovered"])
        self.assertEqual(events[2].message.target_refs, ("p1",))
        self.assertIsNone(events[3].message)
        self.assertFalse(events[3].result.metrics["peer_understanding"]["valid"])
        self.assertEqual(events[3].result.metrics["llm_calls"], 2)
        self.assertEqual(len(events), 4)

    def test_graph_repair_keeps_peer_focus_and_derives_one_safe_step(self):
        first = structured_call("Claim", self.b, ("p1",))
        fn = first["choices"][0]["message"]["tool_calls"][0]["function"]
        args = json.loads(fn["arguments"])
        nodes = args["argument"]["nodes"]
        nodes[1]["citations"] = []
        fn["arguments"] = json.dumps(args)
        nodes[1]["citations"] = [self.b]
        nodes.append(dict(id="a1", role="assumption", basis="interpretation",
                          text="Assumed condition", citations=[]))
        repair = response("answer", nodes=nodes, warrant="Joint support", target_refs=["p1"])
        turns = self.openings + [summary()] + structured_turn(self.a, "A", ("p1",))
        turns += [summary()] + structured_turn(self.b, "B", ("p1",))[:2] + [first, repair]
        retry_index = len(turns) - 1
        for key in (self.a, self.b):
            turns += [summary()] + structured_turn(key, "Reply", ("p1",))
        events = self.exchange(turns)
        self.assertEqual(len(events), 6)
        event = events[3]
        self.assertTrue(event.result.metrics["recovered"])
        self.assertEqual(event.result.metrics["correction_count"], 1)
        self.assertEqual(event.result.metrics["peer_understanding"]["llm_calls"], 1)
        step, = event.message.argument.inferences
        self.assertEqual((step.premises, step.conclusion), (("p1", "a1"), "t1"))
        request = self.client.complete.call_args_list[retry_index].args[0]
        props = request["tools"][0]["function"]["parameters"]["properties"]
        self.assertEqual(set(props), {"nodes", "warrant", "target_refs"})
        self.assertEqual(props["target_refs"]["items"]["enum"], ["p1"])

    def test_self_loop_repair_still_rejects_unread_evidence(self):
        first = structured_call("Claim", self.a)
        fn = first["choices"][0]["message"]["tool_calls"][0]["function"]
        args = json.loads(fn["arguments"])
        args["argument"]["inferences"][0]["premises"].append("t1")
        fn["arguments"] = json.dumps(args)
        nodes = args["argument"]["nodes"]
        nodes[1]["citations"] = [self.b]
        repair = response("answer", nodes=nodes, warrant="Joint support", target_refs=[])
        events = self.exchange(self.openings[:2] + [first, repair] + self.openings[3:])
        self.assertEqual(len(events), 2)
        self.assertIn("cannot conclude", events[0].result.metrics["correction_reasons"][0])
        self.assertIn("Unread citation", events[0].result.error)
        self.assertIsNone(events[0].message)
        self.assertEqual(events[0].result.metrics["llm_calls"], 4)

    def test_condition_pair_changes_only_one_node_in_the_request(self):
        self.client.complete.return_value = summary("a1")
        contexts = []
        for _, question, target in cases():
            reading = read_peer(self.client, "epictetus", question, target)
            self.assertEqual(reading.sender_id, "epicurus")
            contexts.append(json.loads(self.client.complete.call_args.args[0]["messages"][1]["content"]))
        conditions = [c["argument"]["nodes"][2].pop("text") for c in contexts]
        self.assertNotEqual(*conditions)
        self.assertEqual(*contexts)

    def test_invalid_readings_and_wrong_recipient(self):
        _, question, target = next(cases())
        with self.assertRaises(ValueError):
            read_peer(self.client, "mill", question, target)
        self.client.complete.assert_not_called()
        for bad in [summary("p9"), summary(reason=" "), response("read_peer", sender_id="fake"), {}]:
            self.client.complete.return_value = bad
            with self.assertRaises(ValueError):
                read_peer(self.client, "epictetus", question, target)

    def test_multiple_calls_retry_once_without_using_first_proposal(self):
        _, question, target = next(cases())
        multiple = summary("p1")
        multiple["choices"][0]["message"]["tool_calls"] *= 2
        self.client.complete.side_effect = [multiple, summary("a1")]
        with redirect_stderr(StringIO()) as log:
            result = read_peer(self.client, "epictetus", question, target)
        self.assertEqual(result.focus_ref, "a1")
        self.assertIn("tool_calls=2", log.getvalue())
        first, second = self.client.complete.call_args_list
        self.assertEqual(first.args[0]["messages"][1], second.args[0]["messages"][1])
        self.assertNotEqual(first.args[0]["messages"][0], second.args[0]["messages"][0])

    def test_missing_and_truncated_calls_report_diagnostics(self):
        _, question, target = next(cases())
        truncated = summary()
        truncated["choices"][0]["finish_reason"] = "length"
        self.client.complete.side_effect = [
            {"choices": [{"finish_reason": "stop", "message": {}}]}, truncated]
        with redirect_stderr(StringIO()) as log:
            with self.assertRaisesRegex(ValueError, "finish_reason='length', tool_calls=1"):
                read_peer(self.client, "epictetus", question, target)
        self.assertIn("finish_reason='stop', tool_calls=0", log.getvalue())
        self.assertEqual(self.client.complete.call_count, 2)

    def test_transport_errors_are_not_retried(self):
        _, question, target = next(cases())
        self.client.complete.side_effect = TimeoutError()
        with self.assertRaises(TimeoutError):
            read_peer(self.client, "epictetus", question, target)
        self.client.complete.assert_called_once()
