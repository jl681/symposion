"""The draft format supplies reasons. Only the builder assigns public graph IDs."""

from copy import deepcopy
from dataclasses import asdict
import unittest

from symposion.agent.tools.argument_draft import InvalidGraph, build_argument, draft_issues
from symposion.agent.tools.structured_answer import _decode
from symposion.domain.argument import Argument
from tests.fixtures.debates import draft_args


class ArgumentDraftTests(unittest.TestCase):
    def setUp(self):
        args = draft_args("Pain need not determine happiness.", "book_s1")
        self.nodes = args["draft"]
        self.questions = args["questions"]

    def test_stances_preserve_citations_questions_and_only_explicit_acceptance(self):
        source, thesis = self.nodes
        for basis in ("interpretation", "application"):
            for decision, prefix in ((True, "endorse"), (False, "consider")):
                canonical = [source, dict(thesis, basis=basis, endorse=decision)]
                tagged = [dict(source, stance="textual"), dict(thesis, stance=f"{prefix}_{basis}")]
                for item in tagged:
                    del item["basis"]
                    item.pop("endorse", None)
                expected = build_argument(canonical, self.questions)
                self.assertEqual(build_argument(tagged, self.questions, tagged=True), expected)
                self.assertEqual(expected[1], ("t1",) if decision else ())
                with self.assertRaisesRegex(ValueError, "Textual nodes require"):
                    build_argument([dict(tagged[0], citations=[]), tagged[1]], [], tagged=True)
                with self.assertRaisesRegex(ValueError, "Invalid draft node"):
                    build_argument(tagged, [])
                tagged[1]["text"] = "$revision"
                action = _decode(dict(draft=tagged, questions=self.questions), True, draft=True,
                                 tagged=True, focus_ref="a1", statement="A narrower claim.")
                self.assertEqual(action.argument.thesis.text, "A narrower claim.")
                self.assertEqual(action.target_refs, ("a1",))
                self.assertEqual(action.endorsed_refs, expected[1])

    def test_unknown_or_mixed_stances_cannot_grant_acceptance(self):
        for extra, issue in (({}, "missing_stance"), (dict(stance=[]), "invalid_stance"),
                             (dict(stance="endorse_textual"), "invalid_stance"),
                             (dict(stance="textual", endorse=False), "mixed_fields"),
                             (dict(stance="textual", basis="textual"), "mixed_fields")):
            with self.subTest(extra=extra), self.assertRaises(InvalidGraph) as error:
                _decode(dict(draft=[extra], questions=[], target_refs=[]), True, draft=True, tagged=True)
            self.assertEqual(error.exception.draft_issues, {issue: 1})

    def test_missing_null_string_and_integer_decisions_and_disconnected_chain(self):
        source, thesis = self.nodes
        pending = dict(source, basis="application")
        draft = [dict(source, endorse=True), pending, dict(pending, endorse=None),
                 dict(pending, endorse=1), dict(pending, endorse="SECRET",
                                                support=[dict(premises=[2, 3, 4], warrant="Unused.")]), thesis]
        self.assertEqual(draft_issues(draft, tagged=False),
                         dict(ineligible_decision=1, missing_decision=1, invalid_decision_type=3, disconnected=4))
        with self.assertRaises(InvalidGraph) as error:
            _decode(dict(draft=draft, questions=[], target_refs=[]), True, draft=True)
        self.assertNotIn("SECRET", str(error.exception.draft_issues))

    def test_joint_support_intermediate_claim_and_independent_reasons_survive_publication(self):
        evidence, thesis = self.nodes
        assumption = dict(role="assumption", basis="interpretation", text="Judgment remains possible.",
                          support=[], citations=[], endorse=False)
        intermediate = dict(assumption, role="premise", text="The sufferer can still choose.", endorse=True,
                            support=[dict(premises=[1, 2], warrant="The distinction still applies.")])
        other = dict(evidence, text="A separate argument about endurance.", citations=["book_s2"])
        thesis["support"] = [dict(premises=[3], warrant="Happiness depends on choice."),
                             dict(premises=[4], warrant="Endurance is a second route.")]
        draft = [evidence, assumption, intermediate, other, dict(thesis, endorse=True)]
        original = deepcopy(draft)
        graph, endorsed = build_argument(draft, self.questions)
        self.assertEqual([n.id for n in graph.nodes], ["t1", "p1", "a1", "p2", "p3", "q1"])
        self.assertEqual([(s.id, s.premises, s.conclusion, s.warrant) for s in graph.inferences], [
            ("i1", ("p1", "a1"), "p2", "The distinction still applies."),
            ("i2", ("p2",), "t1", "Happiness depends on choice."),
            ("i3", ("p3",), "t1", "Endurance is a second route."),
        ])
        self.assertEqual(graph.passage_ids, ("book_s1", "book_s2"))
        self.assertEqual(graph.questions[0].addressed_to, "epicurus")
        self.assertEqual(endorsed, ("p2", "t1"))
        self.assertTrue(all("endorse" not in node for node in asdict(graph)["nodes"]))
        self.assertEqual(Argument.from_dict(asdict(graph)), graph)
        self.assertEqual(build_argument(draft, self.questions), (graph, endorsed))
        self.assertEqual(draft, original)

    def test_support_requires_distinct_previous_integer_positions(self):
        for premises in ([], [1, 1], [0], [-1], [2], [3], [True], [1.0], ["p1"], ["1"], 1, None):
            with self.subTest(premises=premises), self.assertRaisesRegex(ValueError, "Draft (premises|support)"):
                self.nodes[1]["support"][0]["premises"] = premises
                build_argument(self.nodes, [])

    def test_never_supply_missing_support_or_drop_an_unconnected_claim(self):
        premise, thesis = self.nodes
        for nodes, reason in (
            ([premise, dict(thesis, support=[])], "at least one inference"),
            ([premise, dict(thesis, support=[dict(premises=[1], warrant=" ")])], "nonempty warrant"),
            ([premise, thesis, dict(premise, text="Unrelated.")], "does not support the thesis"),
            ([premise, thesis, dict(thesis, text="Second thesis.")], "exactly one thesis"),
            ([dict(premise, role="question"), thesis], "separate questions list"),
            ([dict(premise, citations=[]), thesis], "Textual nodes require"),
            ([premise, dict(thesis, basis="dialogue")], "cannot submit dialogue nodes"),
        ):
            with self.subTest(reason=reason), self.assertRaisesRegex(ValueError, reason):
                build_argument(nodes, [])

    def test_reject_supplied_ids_explicit_conclusions_and_malformed_entries(self):
        evidence, thesis = self.nodes
        for change in (dict(id="p9"), dict(support=None), dict(support=[None]),
                       dict(support=[dict(premises=[1])]), dict(support=[dict(thesis["support"][0], id="i8")]),
                       dict(support=[dict(thesis["support"][0], conclusion="t1")])):
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, "Invalid draft"):
                build_argument([evidence, dict(thesis, **change)], [])

    def test_questions_have_their_own_order_and_never_move_endorsements_or_support(self):
        question, = self.questions
        questions = [question, dict(question, text="Which case?", addressed_to="user", citations=["book_s2"]),
                     dict(question, text="Is pain constant?", addressed_to="all")]
        self.nodes[1]["endorse"] = True
        original, refs = build_argument(self.nodes, [])
        graph, endorsed = build_argument(self.nodes, questions)
        self.assertEqual([(q.id, q.addressed_to) for q in graph.questions],
                         [("q1", "epicurus"), ("q2", "user"), ("q3", "all")])
        self.assertEqual(graph.nodes[:2], original.nodes)
        self.assertEqual(graph.inferences, original.inferences)
        self.assertEqual(endorsed, refs)
        self.assertEqual(refs, ("t1",))
        self.assertEqual(graph.passage_ids, ("book_s1", "book_s2"))
        with self.assertRaisesRegex(ValueError, "Unread citation"):
            graph.validate_citations(["book_s1"])
        self.nodes[0].update(basis="interpretation", citations=[], endorse=False)
        with self.assertRaisesRegex(ValueError, "citation on a non-question"):
            build_argument(self.nodes, questions)

    def test_reject_claim_addresses_and_question_claim_fields(self):
        question, = self.questions
        for value in ("", "epicurus", None):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "Only a question"):
                build_argument([dict(self.nodes[0], addressed_to=value), self.nodes[1]], [])
        for extra in (dict(role="question"), dict(id="q7"), dict(endorse=True), dict(endorse=False),
                      dict(support=[]), dict(addressed_to=""), dict(addressed_to=None), dict(text=" ")):
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                build_argument(self.nodes, [dict(question, **extra)])
        for values in (None, {}, "question", [None], [1], [dict(question, basis="dialogue")]):
            with self.subTest(values=values), self.assertRaises(ValueError):
                build_argument(self.nodes, values)

    def test_textual_reports_need_no_decision_and_cannot_introduce_a_commitment(self):
        evidence, thesis = self.nodes
        self.assertNotIn("endorse", evidence)
        self.assertEqual(build_argument(self.nodes, [])[1], ())
        self.assertEqual(build_argument([dict(evidence, endorse=False), thesis], [])[1], ())
        for value in (True, 1, 0, "false", None, [], {}):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "Endorse only non-textual"):
                build_argument([dict(evidence, endorse=value), thesis], [])

    def test_eligibility_requires_a_boolean_and_excludes_reports_and_duplicate_claims(self):
        evidence, thesis = self.nodes
        for value in (1, 0, "true", "false", None, {}, []):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "boolean endorse"):
                build_argument([evidence, dict(thesis, endorse=value)], [])
        for basis in ("application", "interpretation"):
            claim = dict(thesis, basis=basis)
            del claim["endorse"]
            with self.subTest(basis=basis), self.assertRaisesRegex(ValueError, "boolean endorse"):
                build_argument([evidence, claim], [])
        assumption = dict(evidence, role="assumption", basis="interpretation", endorse=True)
        _, refs = build_argument([assumption, thesis], [])
        self.assertEqual(refs, ("a1",))
        with self.assertRaisesRegex(ValueError, "Endorse each claim only once"):
            build_argument([assumption, dict(thesis, text=assumption["text"], endorse=True)], [])
