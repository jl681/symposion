import json
import unittest

from symposion.cli.policy import MILL, QUESTION, build_request
from symposion.agent.runtime import run
from symposion.agent.policy import parse_action

from tests.fixtures.responses import response


class PolicyTests(unittest.TestCase):
    def test_context_and_actions_follow_runtime_state(self):
        key = next(iter(MILL))
        requests = []
        replies = iter([
            response("read", passage_id=key),
            response("answer", clarification="Who is harmed?",
                     interpretation="Consider happiness.", application="Compare harms.",
                     citation=key),
        ])

        def decide(state):
            requests.append(build_request(state, "fixture", MILL))
            return parse_action(next(replies))

        _, answer = run(QUESTION, decide, MILL)
        self.assertEqual(answer.citation, key)
        first, second = requests
        self.assertNotIn(MILL[key], json.dumps(first))
        self.assertEqual([t["function"]["name"] for t in first["tools"]], ["read"])
        self.assertEqual(second["tools"][1]["function"]["name"], "answer")
        read, answer_tool = (t["function"]["parameters"] for t in second["tools"])
        self.assertEqual(read["properties"]["passage_id"]["enum"], list(MILL))
        self.assertEqual(answer_tool["required"], ["clarification", "interpretation", "application", "citation"])
        self.assertEqual(answer_tool["properties"]["citation"]["enum"], [key])
        self.assertEqual(json.loads(second["messages"][1]["content"])["observations"],
                         [{"passage_id": key, "text": MILL[key]}])

    def test_invalid_calls(self):
        multiple = response("read", passage_id="x")
        multiple["choices"][0]["message"]["tool_calls"] *= 2
        for reply in (multiple, {}, response("delete"), response("answer"),
                      response("read", passage_id=42)):
            with self.subTest(reply=reply), self.assertRaises(ValueError):
                parse_action(reply)

    def test_parallel_search_replans_after_one_action(self):
        from contextlib import redirect_stderr
        from io import StringIO
        reply = response("search", query="opinion")
        calls = reply["choices"][0]["message"]["tool_calls"]
        calls.append(response("search", query="truth")["choices"][0]["message"]["tool_calls"][0])
        with redirect_stderr(StringIO()) as log:
            self.assertEqual(parse_action(reply, retrieval=True).query, "opinion")
        self.assertIn("Taking only the first", log.getvalue())
        calls[1]["function"]["name"] = "answer"
        with self.assertRaisesRegex(ValueError, "conflicting"):
            parse_action(reply, retrieval=True)

    def test_complete_call_with_stop_and_truncated_call(self):
        reply = response("search", query="truth")
        choice = reply["choices"][0]
        choice["finish_reason"] = "stop"
        choice["message"]["tool_calls"][0]["function"]["arguments"] = {"query": "truth"}
        self.assertEqual(parse_action(reply, retrieval=True).query, "truth")
        choice["finish_reason"] = "length"
        with self.assertRaisesRegex(ValueError, "length"):
            parse_action(reply, retrieval=True)
        choice.update(finish_reason="stop", message={"content": "text"})
        with self.assertRaisesRegex(ValueError, "tool_calls=0"):
            parse_action(reply, retrieval=True)
