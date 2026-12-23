import json

from symposion.domain.profile import EPICTETUS_PROFILE
from symposion.agent.tool_registry import InvalidAnswer, tools_for
from symposion.agent.policy import parse_action
from symposion.knowledge.corpus import Corpus
from symposion.mas.argument import Argument
from symposion.paths import PACKAGE

from tests.fixtures.debates import structured_call
from tests.fixtures.responses import response
from tests.fixtures.structured_exchange import StructuredExchangeTestCase


class StructuredDecodingTests(StructuredExchangeTestCase):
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
