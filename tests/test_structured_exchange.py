import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock

from symposion.agent.profile import EPICTETUS_PROFILE, EPICURUS_PROFILE
from symposion.agent.tool_registry import InvalidAnswer, tools_for
from symposion.agent.policy import parse_action
from symposion.cli import main
from symposion.knowledge.corpus import Corpus
from symposion.mas.argument import Argument, ARGUMENT_SCHEMA_VERSION
from symposion.mas.decentralized import run_decentralized
from symposion.mas.independent import Participant
from symposion.mas.messages import DebateMessage, build_inbox
from symposion.paths import PACKAGE
from tests.test_llm_policy import response


def structured_call(text, citation, refs=(), *, include_question=True):
    nodes = [
        {"id": "t1", "role": "thesis", "basis": "interpretation", "text": text,
         "citations": []},
        {"id": "p1", "role": "premise", "basis": "textual",
         "text": f"Evidence from {citation}.", "citations": [citation]},
    ]
    if include_question:
        nodes.append({"id": "q1", "role": "question", "basis": "interpretation",
                      "text": "Which premise should we examine?", "citations": []})
    return response(
        "answer",
        argument={
            "nodes": nodes,
            "inferences": [{"premises": ["p1"], "conclusion": "t1",
                            "warrant": "The cited passage supports the thesis."}],
        },
        target_refs=list(refs),
    )


def structured_turn(key, text, refs=(), tokens=4):
    calls = [
        response("search", query="pain"),
        response("read", passage_id=key),
        structured_call(text, key, refs),
    ]
    for call in calls:
        call["usage"] = dict(prompt_tokens=tokens, completion_tokens=2)
    return calls


class StructuredExchangeTests(unittest.TestCase):
    def setUp(self):
        self.roster = [Participant(p, Corpus(PACKAGE / "data" / p.agent_id))
                       for p in (EPICTETUS_PROFILE, EPICURUS_PROFILE)]
        self.keys = [p.corpus.search("pain")[0].id for p in self.roster]
        self.client = Mock(model="fixture")
        self.out, self.err = StringIO(), StringIO()
        for stream in (redirect_stdout(self.out), redirect_stderr(self.err)):
            stream.__enter__()
            self.addCleanup(stream.__exit__, None, None, None)

    def test_rendering_visibility_and_schema(self):
        turns = []
        for round_id in range(1, 4):
            for index, key in enumerate(self.keys):
                refs = () if round_id == 1 else ("i1",)
                turns.extend(structured_turn(key, f"Round {round_id} agent {index}", refs=refs))
        self.client.complete.side_effect = turns

        events = run_decentralized("Pain?", self.roster, self.client, structured=True)

        self.assertEqual(len(events), 6)
        self.assertEqual(self.client.complete.call_count, 18)
        for index, event in enumerate(events):
            message = event.message
            self.assertIsInstance(message.argument, Argument)
            self.assertEqual(message.body, message.argument.render())
            self.assertEqual(message.passage_ids, (self.keys[index % 2],))
            peer = self.roster[1 - index % 2].profile.agent_id
            expected = tuple(f"{n}-{peer}" for n in range(1, event.round_id))
            self.assertEqual(event.inbox_ids, expected)
            self.assertEqual(message.target_message_id, expected[-1] if expected else None)
            self.assertEqual(message.target_refs, () if event.round_id == 1 else ("i1",))
            self.assertEqual(event.result.metrics["actions"], ["search", "read", "answer"])
            self.assertEqual(event.result.metrics["llm_calls"], 3)
        for index, event in enumerate(events):
            self.assertTrue(event.result.metrics["first_pass_valid"])
            self.assertEqual(event.result.metrics["correction_count"], 0)
            self.assertIsNone(event.result.metrics["recovered"])
            first = index * 3
            request = self.client.complete.call_args_list[first + 2].args[0]
            answer_tool = next(t for t in request["tools"]
                               if t["function"]["name"] == "answer")
            properties = answer_tool["function"]["parameters"]["properties"]
            self.assertEqual(set(properties), {"argument", "target_refs"})
            step = properties["argument"]["properties"]["inferences"]["items"]
            self.assertEqual(set(step["properties"]), {"premises", "conclusion", "warrant"})
            node = properties["argument"]["properties"]["nodes"]["items"]
            self.assertIs(properties["argument"]["additionalProperties"], False)
            self.assertIs(node["additionalProperties"], False)
            self.assertEqual(node["properties"]["citations"]["items"]["enum"],
                             [self.keys[index % 2]])
            self.assertEqual(node["properties"]["role"]["enum"],
                             ["thesis", "premise", "assumption", "question"])
            self.assertIn("typed argument graph", request["messages"][0]["content"])
            context = json.loads(request["messages"][-1]["content"])
            self.assertEqual(context.get("target_message_id"), event.message.target_message_id)
            self.assertNotIn(self.keys[1 - index % 2],
                             json.dumps(request["messages"][:-1]))
            self.assertNotIn(self.keys[1 - index % 2],
                             json.dumps(context["observations"]))
            if event.round_id > 1:
                target_inbox = context["inbox"][-1]
                target_argument = Argument.from_dict(target_inbox["argument"])
                for item in context["inbox"]:
                    self.assertNotIn("body", item)
                    self.assertNotIn("passage_ids", item)
                peer_message = next(e.message for e in events if e.message.id == target_inbox["id"])
                self.assertEqual(peer_message.body, target_argument.render())
                self.assertEqual(properties["target_refs"]["items"]["enum"], ["i1", "p1"])
                self.assertIn("argument", target_inbox)
                self.assertEqual(target_inbox["target_refs"],
                                 [] if event.round_id == 2 else ["i1"])
                self.assertEqual(context["target_message_id"], event.inbox_ids[-1])
                history_answer = json.loads(request["messages"][2]["content"])
                self.assertIn("argument", history_answer)
                self.assertEqual(history_answer["argument"]["nodes"][0]["id"], "t1")
            else:
                self.assertEqual(context.get("inbox"), None)
                self.assertIsNone(context.get("target_message_id"))

    def test_invalid_target_ref_gets_one_structured_correction(self):
        first, second = self.keys
        turns = (structured_turn(first, "Opening A") + structured_turn(second, "Opening B")
                 + structured_turn(first, "Placeholder")[:2]
                 + [structured_call("Wrong target", first, refs=("p9",)),
                    structured_call("Corrected target", first, refs=("p1",))]
                 + structured_turn(second, "Objection B", refs=("p1",))
                 + structured_turn(first, "Reply A", refs=("p1",))
                 + structured_turn(second, "Reply B", refs=("p1",)))
        self.client.complete.side_effect = turns

        events = run_decentralized("Pain?", self.roster, self.client, structured=True)

        self.assertEqual(len(events), 6)
        self.assertEqual(self.client.complete.call_count, 19)
        self.assertEqual(events[2].result.metrics["llm_calls"], 4)
        self.assertEqual(events[2].message.target_refs, ("p1",))
        self.assertIn("Corrected target", events[2].message.body)
        metrics = events[2].result.metrics
        self.assertFalse(metrics["first_pass_valid"])
        self.assertEqual(metrics["correction_count"], 1)
        self.assertEqual(metrics["correction_reasons"], ["Unknown target reference: p9"])
        self.assertTrue(metrics["recovered"])
        original, retry = [self.client.complete.call_args_list[i].args[0] for i in (8, 9)]
        self.assertEqual(original["messages"][1:], retry["messages"][1:])
        self.assertEqual([t["function"]["name"] for t in retry["tools"]], ["answer"])
        self.assertIn("Unknown target reference: p9", retry["messages"][0]["content"])
        self.assertIn("Allowed target_refs", retry["messages"][0]["content"])
        self.assertIn("p1", retry["messages"][0]["content"])

    def test_question_target_fails_after_one_retry(self):
        first, second = self.keys
        self.client.complete.side_effect = (
            structured_turn(first, "Opening A") + structured_turn(second, "Opening B")
            + structured_turn(first, "Wrong target", refs=("q1",))
            + [structured_call("Still wrong", first, refs=("t1",))]
            + structured_turn(second, "Objection B", refs=("p1",)))
        events = run_decentralized("Pain?", self.roster, self.client, structured=True)
        self.assertEqual(len(events), 4)
        self.assertIsNone(events[2].message)
        metrics = events[2].result.metrics
        self.assertIs(metrics["first_pass_valid"], False)
        self.assertIs(metrics["recovered"], False)
        self.assertEqual(metrics["correction_count"], 1)
        retry = self.client.complete.call_args_list[9].args[0]
        self.assertIn('Allowed target_refs: ["i1", "p1"]', retry["messages"][0]["content"])

    def test_opening_and_response_target_refs_corrections(self):
        first, second = self.keys
        turns = (structured_turn(first, "Placeholder")[:2]
                 + [structured_call("Untargeted opening", first, refs=("p1",)),
                    structured_call("Opening A", first)]
                 + structured_turn(second, "Opening B")
                 + structured_turn(first, "Placeholder")[:2]
                 + [structured_call("Untargeted objection", first),
                    structured_call("Objection A", first, refs=("p1",))]
                 + structured_turn(second, "Objection B", refs=("p1",))
                 + structured_turn(first, "Reply A", refs=("p1",))
                 + structured_turn(second, "Reply B", refs=("p1",)))
        self.client.complete.side_effect = turns

        events = run_decentralized("Pain?", self.roster, self.client, structured=True)

        self.assertEqual(len(events), 6)
        self.assertEqual(self.client.complete.call_count, 20)
        self.assertEqual(events[0].result.metrics["llm_calls"], 4)
        self.assertEqual(events[2].result.metrics["llm_calls"], 4)
        self.assertEqual(events[0].message.target_refs, ())
        self.assertEqual(events[2].message.target_refs, ("p1",))
        opening_retry = self.client.complete.call_args_list[3].args[0]
        self.assertIn("opening cannot target", opening_retry["messages"][0]["content"])
        response_retry = self.client.complete.call_args_list[10].args[0]
        self.assertIn("must target a node or inference",
                      response_retry["messages"][0]["content"])

    def test_unread_citation_and_missing_question_get_corrections(self):
        first, second = self.keys
        unread = response("answer", **{
            "argument": {
                "nodes": [
                    {"id": "t1", "role": "thesis", "basis": "interpretation",
                     "text": "Bad citation", "citations": []},
                    {"id": "p1", "role": "premise", "basis": "textual",
                     "text": "Unread source", "citations": ["epictetus_epicench_s9"]},
                    {"id": "q1", "role": "question", "basis": "interpretation",
                     "text": "Question?", "citations": []},
                ],
                "inferences": [{"id": "i1", "premises": ["p1"], "conclusion": "t1",
                                "warrant": "Warrant."}],
            },
            "target_refs": [],
        })
        missing_question = structured_call("No question", first, include_question=False)
        turns = (structured_turn(first, "Placeholder")[:2] + [unread, structured_turn(first, "Opening A")[-1]]
                 + structured_turn(second, "Opening B")
                 + structured_turn(first, "Objection A", refs=("p1",))[:2]
                 + [missing_question, structured_call("Objection A", first, refs=("p1",))]
                 + structured_turn(second, "Objection B", refs=("p1",))
                 + structured_turn(first, "Reply A", refs=("p1",))
                 + structured_turn(second, "Reply B", refs=("p1",)))
        self.client.complete.side_effect = turns

        events = run_decentralized("Pain?", self.roster, self.client, structured=True)

        self.assertEqual(len(events), 6)
        self.assertEqual(events[0].result.metrics["llm_calls"], 4)
        self.assertEqual(events[2].result.metrics["llm_calls"], 4)
        self.assertEqual(events[0].message.passage_ids, (first,))
        self.assertEqual(events[2].message.passage_ids, (first,))
        retry = self.client.complete.call_args_list[3].args[0]
        self.assertIn("Unread citation: epictetus_epicench_s9", retry["messages"][0]["content"])
        retry_question = self.client.complete.call_args_list[10].args[0]
        self.assertIn("question node", retry_question["messages"][0]["content"])

    def test_runtime_assigns_inference_ids_without_changing_references(self):
        registry = tools_for(EPICTETUS_PROFILE, structured=True)
        raw = structured_call("Claim", self.keys[0], refs=("i1",))
        fn = raw["choices"][0]["message"]["tool_calls"][0]["function"]
        args = json.loads(fn["arguments"])
        graph = args["argument"]
        graph["nodes"][1]["id"] = "i1"
        graph["inferences"] = [
            dict(id="i1", premises=["i1"], conclusion="t1", warrant="Reason one"),
            dict(id="inf_2", premises=["i1"], conclusion="t1", warrant="Reason two"),
        ]
        fn["arguments"] = json.dumps(args)
        answer = parse_action(raw, retrieval=True, agentic=True, registry=registry)
        self.assertEqual([step.id for step in answer.argument.inferences], ["i2", "i3"])
        self.assertEqual(answer.argument.inferences[0].premises, ("i1",))
        self.assertEqual(answer.target_refs, ("i1",))
        with self.assertRaises(ValueError):
            Argument.from_dict(graph)
        graph["nodes"].append(graph["nodes"][1])
        fn["arguments"] = json.dumps(args)
        with self.assertRaisesRegex(InvalidAnswer, "Node IDs must be unique"):
            parse_action(raw, retrieval=True, agentic=True, registry=registry)

    def test_structured_decoder_rejections(self):
        corpus = Corpus(PACKAGE / "data" / "epictetus")
        key = corpus.search("pain")[0].id
        registry = tools_for(EPICTETUS_PROFILE, structured=True)
        cases = [
            response("answer", argument={"nodes": []}, target_refs=[]),
            response("answer", argument={"nodes": [
                {"id": "t1", "role": "thesis", "basis": "interpretation",
                 "text": "Only thesis", "citations": []}], "inferences": []}, target_refs=[]),
            response("answer", argument={"nodes": [
                {"id": "t1", "role": "thesis", "basis": "interpretation",
                 "text": "No citations", "citations": []},
                {"id": "p1", "role": "premise", "basis": "textual",
                 "text": "Quoted", "citations": []}],
                "inferences": [{"id": "i1", "premises": ["p1"], "conclusion": "t1",
                                "warrant": "Why."}]}, target_refs=[]),
            response("answer", argument={"nodes": [], "inferences": []}, target_refs=["bad"]),
            response("answer", argument={
                "nodes": [{"id": "t1", "role": "thesis", "basis": "interpretation",
                           "text": "x", "citations": []},
                          {"id": "p1", "role": "premise", "basis": "textual",
                           "text": "y", "citations": [key]}],
                "inferences": [{"id": "i1", "premises": ["p1"], "conclusion": "t1",
                                "warrant": "Why."}]}, target_refs=[], extra=True),
            response("answer", argument={"nodes": [], "inferences": []}, target_refs=[],
                     interpretation="Legacy free text is not accepted"),
        ]
        for raw in cases:
            with self.subTest(raw=raw), self.assertRaises(InvalidAnswer):
                parse_action(raw, retrieval=True, agentic=True, registry=registry)

    def test_structured_cli_transcript_and_inbox_replay(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "structured.jsonl"
            main(["debate", "--topology", "decentralized", "--structured-arguments",
                  "--transcript", str(path)])
            rows = [json.loads(line) for line in path.read_text().splitlines()]
        self.assertEqual(len(rows), 6)
        self.assertEqual({row["protocol"] for row in rows}, {"structured"})
        self.assertEqual({row["argument_schema_version"] for row in rows},
                         {ARGUMENT_SCHEMA_VERSION})
        log = []
        for row in rows:
            self.assertIsNone(row["result"]["metrics"]["first_pass_valid"])
            message = DebateMessage(**row["message"])
            self.assertIsInstance(message.argument, Argument)
            self.assertEqual(message.body, message.argument.render())
            self.assertIn("argument", row["result"]["answer"])
            log.append(message)
        for row in rows:
            inbox = build_inbox(row["result"]["agent_id"], log, round_id=row["round_id"])
            self.assertEqual([m.id for m in inbox], row["inbox_ids"])
        self.assertEqual(log[2].target_message_id, "1-epicurus")
        self.assertEqual(log[3].target_message_id, "1-epictetus")
        self.assertEqual(log[2].target_refs, ("p1",))
        self.assertEqual(log[3].target_refs, ("p1",))
