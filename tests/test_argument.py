import json
import unittest
from dataclasses import asdict

from symposion.agent.actions import StructuredAnswer
from symposion.agent.dialogue import PASSAGE_ID
from symposion.mas.argument import (
    ARGUMENT_SCHEMA_VERSION, Argument, ArgumentBasis, ArgumentNode, Inference, NodeRole,
    is_argument_id,
)
from symposion.mas.messages import DebateMessage, build_inbox, validate_target_refs


def valid_argument(citations=("mill_p1",)):
    return Argument(
        nodes=(
            ArgumentNode("t1", "thesis", "interpretation", "Suppression is unjustified."),
            ArgumentNode("p1", "premise", "textual", "Mill warns that opinion may be true.", citations),
            ArgumentNode("a1", "assumption", "interpretation", "People can always err."),
            ArgumentNode("q1", "question", "interpretation", "Who decides whether an opinion is false?"),
        ),
        inferences=(
            Inference("i1", ("p1", "a1"), "t1", "Fallibility blocks justified suppression."),
        ),
    )


class ArgumentTests(unittest.TestCase):
    def test_question_cannot_be_the_only_cited_node(self):
        data = json.loads(json.dumps(asdict(valid_argument())))
        data["nodes"][1].update(basis="interpretation", citations=[])
        data["nodes"][3]["citations"] = ["mill_p1"]
        with self.assertRaisesRegex(ValueError, "non-question"):
            Argument.from_dict(data)

    def test_round_trip_render_and_id_namespace(self):
        argument = valid_argument()
        data = json.loads(json.dumps(asdict(argument)))
        self.assertEqual(Argument.from_dict(data), argument)
        self.assertEqual(Argument.from_dict(asdict(argument)), argument)
        rendered = argument.render()
        self.assertEqual(rendered, argument.render())
        for token in ("[t1]", "[p1]", "[a1]", "[q1]", "[i1]", "mill_p1",
                      "Fallibility blocks justified suppression."):
            self.assertIn(token, rendered)
        self.assertEqual(argument.thesis.id, "t1")
        self.assertEqual([node.id for node in argument.questions], ["q1"])
        self.assertEqual(argument.passage_ids, ("mill_p1",))
        self.assertEqual(ARGUMENT_SCHEMA_VERSION, 1)
        self.assertTrue(all(is_argument_id(ref) for ref in argument.ref_ids))
        self.assertEqual(PASSAGE_ID.findall(" ".join(argument.ref_ids)), [])

    def test_node_and_inference_validation(self):
        invalid_nodes = [
            dict(id="T1", role="thesis", basis="interpretation", text="x", citations=()),
            dict(id="p1_x", role="thesis", basis="interpretation", text="x", citations=()),
            dict(id="t1", role="unknown", basis="interpretation", text="x", citations=()),
            dict(id="t1", role="thesis", basis="unknown", text="x", citations=()),
            dict(id="t1", role="thesis", basis="interpretation", text="  ", citations=()),
            dict(id="p1", role="premise", basis="textual", text="x", citations=()),
            dict(id="p1", role="premise", basis="textual", text="x", citations=("a", "a")),
        ]
        for kwargs in invalid_nodes:
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                ArgumentNode(**kwargs)
        invalid_inferences = [
            dict(id="I1", premises=("p1",), conclusion="t1", warrant="why"),
            dict(id="i1", premises=(), conclusion="t1", warrant="why"),
            dict(id="i1", premises=("p1", "p1"), conclusion="t1", warrant="why"),
            dict(id="i1", premises=("t1",), conclusion="t1", warrant="why"),
            dict(id="i1", premises=("bad id",), conclusion="t1", warrant="why"),
            dict(id="i1", premises=("p1",), conclusion="t1", warrant=" "),
        ]
        for kwargs in invalid_inferences:
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                Inference(**kwargs)

    def test_structural_rejections(self):
        t = ArgumentNode("t1", "thesis", "interpretation", "Conclusion.")
        p = ArgumentNode("p1", "premise", "textual", "Premise.", ("k",))
        q = ArgumentNode("q1", "question", "interpretation", "Question?")
        i = Inference("i1", ("p1",), "t1", "Warrant.")
        cases = [
            ((), (i,)),
            ((t,), ()),
            ((t, p), (i, Inference("i1", ("p1",), "t1", "Warrant."))),
            ((t, p), (Inference("t1", ("p1",), "t1", "Warrant."),)),
            ((p,), (i,)),
            ((t, ArgumentNode("t2", "thesis", "interpretation", "Another."), p), (i,)),
            ((t, p), (Inference("i1", ("p9",), "t1", "Warrant."),)),
            ((t, p), (Inference("i1", ("p1",), "p9", "Warrant."),)),
            ((t, p), (Inference("i1", ("q1",), "t1", "Warrant."),)),
            ((t, p), (Inference("i1", ("p1",), "q1", "Warrant."),)),
            ((t, p), (Inference("i1", ("p1",), "t1", "Warrant."),
                      Inference("i2", ("t1",), "p1", "Warrant."))),
            ((t, p, q), (Inference("i1", ("p1",), "t1", "Warrant."),)),
        ]
        # The last case is valid; all preceding cases must fail.
        for nodes, inferences in cases[:-1]:
            with self.subTest(nodes=[node.id for node in nodes],
                              inferences=[inf.id for inf in inferences]), \
                    self.assertRaises(ValueError):
                Argument(nodes, inferences)
        self.assertEqual(Argument(cases[-1][0], cases[-1][1]).thesis.id, "t1")

    def test_cycle_disconnected_and_no_citation(self):
        t = ArgumentNode("t1", "thesis", "interpretation", "Conclusion.")
        p = ArgumentNode("p1", "premise", "textual", "Premise.", ("k",))
        p2 = ArgumentNode("p2", "premise", "interpretation", "Middle.")
        with self.assertRaisesRegex(ValueError, "cycle"):
            Argument((t, p, p2), (
                Inference("i1", ("p1",), "p2", "a"),
                Inference("i2", ("p2",), "p1", "b"),
                Inference("i3", ("p2",), "t1", "c"),
            ))
        with self.assertRaisesRegex(ValueError, "does not support"):
            Argument((t, p, ArgumentNode("p2", "premise", "interpretation", "Unused.")),
                     (Inference("i1", ("p1",), "t1", "Warrant."),))
        uncited = ArgumentNode("t1", "thesis", "interpretation", "Conclusion.")
        uncited_premise = ArgumentNode("p1", "premise", "interpretation", "Premise.")
        with self.assertRaisesRegex(ValueError, "citation"):
            Argument((uncited, uncited_premise),
                     (Inference("i1", ("p1",), "t1", "Warrant."),))

    def test_textual_node_requires_citation_and_argument_checks_read_ids(self):
        with self.assertRaisesRegex(ValueError, "Textual nodes"):
            ArgumentNode("p1", "premise", "textual", "Quoted.", ())
        argument = valid_argument(("mill_p1",))
        argument.validate_citations({"mill_p1"})
        with self.assertRaisesRegex(ValueError, "Unread citation: mill_p2"):
            valid_argument(("mill_p2",)).validate_citations({"mill_p1"})

    def test_from_dict_requires_exact_fields(self):
        data = json.loads(json.dumps(asdict(valid_argument())))
        for change in (
            {"extra": True},
            {"nodes": {}},
            {"inferences": {}},
            {"nodes": [{**data["nodes"][0], "extra": True}]},
            {"inferences": [{**data["inferences"][0], "extra": True}]},
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                Argument.from_dict({**data, **change})


class StructuredMessageTests(unittest.TestCase):
    def test_rendered_body_round_trip_and_legacy_fields(self):
        argument = valid_argument()
        opening = DebateMessage(
            "1-a", 1, "a", ("b",), "opening", argument.render(),
            passage_ids=argument.passage_ids, argument=argument,
        )
        restored = DebateMessage(**json.loads(json.dumps(asdict(opening))))
        self.assertEqual(restored, opening)
        self.assertEqual(restored.argument, argument)
        self.assertEqual(restored.target_refs, ())
        legacy = DebateMessage(**{
            "id": "1-a", "round_id": 1, "sender_id": "a", "recipient_ids": ["b"],
            "kind": "opening", "body": "Plain text", "target_message_id": None,
            "passage_ids": [],
        })
        self.assertIsNone(legacy.argument)
        self.assertEqual(legacy.target_refs, ())

    def test_structured_message_rejects_free_body_and_untargeted_response(self):
        argument = valid_argument()
        with self.assertRaisesRegex(ValueError, "rendered argument"):
            DebateMessage("1-a", 1, "a", ("b",), "opening", "Free text",
                          passage_ids=argument.passage_ids, argument=argument)
        with self.assertRaisesRegex(ValueError, "match node citations"):
            DebateMessage("1-a", 1, "a", ("b",), "opening", argument.render(),
                          passage_ids=("other",), argument=argument)
        with self.assertRaisesRegex(ValueError, "structured response"):
            DebateMessage("2-b", 2, "b", ("a",), "objection", argument.render(),
                          target_message_id="1-a", passage_ids=argument.passage_ids,
                          argument=argument)
        with self.assertRaisesRegex(ValueError, "Target references require"):
            DebateMessage("2-b", 2, "b", ("a",), "objection", "Why?",
                          target_message_id="1-a", target_refs=("p1",))

    def test_target_refs_validate_against_target_argument(self):
        argument = valid_argument()
        opening = DebateMessage("1-a", 1, "a", ("b",), "opening", argument.render(),
                                passage_ids=argument.passage_ids, argument=argument)
        objection = DebateMessage(
            "2-b", 2, "b", ("a",), "objection", argument.render(),
            target_message_id="1-a", passage_ids=argument.passage_ids,
            target_refs=("p1", "i1"), argument=argument,
        )
        self.assertEqual([m.id for m in build_inbox("a", [opening, objection], round_id=3)],
                         ["2-b"])
        validate_target_refs(("p1", "a1", "i1"), opening)
        for target in (opening, objection):
            for refs in (("q1",), ("t1",), ("p1", "q1")):
                with self.assertRaisesRegex(ValueError, "premise, assumption or inference"):
                    validate_target_refs(refs, target)
        invalid = DebateMessage(
            "2-b", 2, "b", ("a",), "objection", argument.render(),
            target_message_id="1-a", passage_ids=argument.passage_ids,
            target_refs=("p9",), argument=argument,
        )
        with self.assertRaisesRegex(ValueError, "Invalid or inaccessible"):
            build_inbox("a", [opening, invalid], round_id=3)
        plain = DebateMessage("1-c", 1, "c", ("d",), "opening", "Plain")
        structured = DebateMessage(
            "2-d", 2, "d", ("c",), "objection", argument.render(),
            target_message_id="1-c", passage_ids=argument.passage_ids,
            target_refs=("p1",), argument=argument,
        )
        with self.assertRaisesRegex(ValueError, "Invalid or inaccessible"):
            build_inbox("c", [plain, structured], round_id=3)

    def test_structured_answer_derives_citations_and_forbids_free_text(self):
        argument = valid_argument()
        answer = StructuredAnswer("", "", "", argument.passage_ids, argument, ("p1",))
        self.assertEqual(answer.citations, ("mill_p1",))
        with self.assertRaisesRegex(ValueError, "free text"):
            StructuredAnswer("Question?", "", "", argument.passage_ids, argument, ("p1",))
        with self.assertRaisesRegex(ValueError, "match node citations"):
            StructuredAnswer("", "", "", ("other",), argument, ("p1",))
