import unittest
from dataclasses import asdict, replace

from symposion.mas.communication.messages import DebateMessage
from symposion.mas.deliberation.targets import TargetQuestion, TargetSelection, target_candidates
from symposion.mas.memory.ownership import MemoryAccess
from symposion.mas.memory.questions import QuestionStatus
from symposion.mas.runtime import OrchestrationRuntime
from tests.fixtures.questions import focus_question, publication
from tests.fixtures.structured_exchange import StructuredExchangeTestCase


class TargetEligibilityTests(unittest.TestCase):
    def test_audience_and_visible_replies_limit_the_same_open_question(self):
        opening = publication("a", ("b", "c"), questions=(
            ("x2", "all"), ("q1", "b"), ("q2", "user"), ("q3", None)))
        b = publication("b", ("a",), target=(opening, "x2"), act="answer_question")
        c = publication("c", ("a",), target=(opening, "x2"), act="defer")
        access = MemoryAccess("owner", "debate", ("a", "b", "c"), "decentralized", 3, (opening, b, c))
        for_b, = target_candidates(access, "b")
        for_c, = target_candidates(access, "c")
        self.assertEqual(for_b.questions, (
            TargetQuestion("x2", "all", "Why?", QuestionStatus.ANSWERED),
            TargetQuestion("q1", "b", "Why?", QuestionStatus.UNANSWERED)))
        self.assertEqual(for_c.questions, (
            TargetQuestion("x2", "all", "Why?", QuestionStatus.RESPONDED),))
        self.assertNotIn("argument", asdict(for_b))
        self.assertNotIn("body", asdict(for_b))

    def test_message_id_selects_the_sender_independently_of_delivery_order(self):
        a = replace(publication("a", ("b",)), id="z")
        c = replace(publication("c", ("b",), questions=(("q1", "user"),)), id="x")
        access = MemoryAccess("owner", "debate", ("a", "b", "c"), "decentralized", 2, (a, c))
        choice = TargetSelection("x", "Return to the earlier argument about choice.")
        candidates = target_candidates(access, "b")
        self.assertEqual({m.message_id: m.sender_id for m in candidates}, {"z": "a", "x": "c"})
        self.assertTrue(all(m.questions == () for m in candidates))
        self.assertIs(choice.resolve(access, "b"), c)
        shuffled = replace(access, completed=(c, a))
        self.assertEqual(target_candidates(shuffled, "b"), candidates)
        self.assertIs(choice.resolve(shuffled, "b"), c)

    def test_resolution_rejects_own_hidden_unstructured_and_absent_messages(self):
        own = publication("a", ("b",))
        hidden = publication("b", ("c",), questions=(("q1", "all"),))
        text = DebateMessage("1-c", 1, "c", ("a",), "opening", "Plain text.")
        access = MemoryAccess("owner", "debate", ("a", "b", "c"), "decentralized", 2,
                              (own, hidden, text))
        self.assertEqual(target_candidates(access, "a"), ())
        for key in (own.id, hidden.id, text.id, "missing", "2-b", "q1"):
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "Ineligible"):
                TargetSelection(key, "Private reason").resolve(access, "a")
        for reader in ("user", "chair", "@runtime", "unknown"):
            self.assertEqual(target_candidates(access, reader), ())
            with self.assertRaisesRegex(ValueError, "Ineligible"):
                TargetSelection(own.id, "Private reason").resolve(access, reader)

    def test_chair_routed_exchange_has_no_free_target_choice(self):
        opening = publication("a", ("b", "chair"))
        partner = publication("b", ("a", "chair"))
        access = MemoryAccess("owner", "debate", ("a", "b"), "hybrid", 2, (opening, partner))
        self.assertEqual(access.inbox("b"), (opening,))
        self.assertEqual(target_candidates(access, "b"), ())
        with self.assertRaisesRegex(ValueError, "Ineligible"):
            TargetSelection(opening.id, "Private reason").resolve(access, "b")

    def test_choice_requires_one_id_and_a_private_reason(self):
        for key, reason in (("", "why"), (["a"], "why"), ("a", "  "), ("a", None)):
            with self.subTest(key=key, reason=reason), self.assertRaises(ValueError):
                TargetSelection(key, reason)
        self.assertNotIn("Private reason", repr(TargetSelection("a", "Private reason")))


class RuntimeTargetTests(StructuredExchangeTestCase):
    def test_previous_and_older_messages_keep_distinct_question_states_without_a_model_call(self):
        runtime = OrchestrationRuntime("Pain?", self.roster, self.client, topology="decentralized",
                                       structured=True, exchange_options={"question_addressing": True})
        routes = {"epictetus": "epicurus", "epicurus": "epictetus"}
        reader = "epicurus"
        self.client.complete.side_effect = focus_question
        self.assertEqual(runtime.target_candidates_for(reader), ())
        opening = runtime.run_round("opening", recipients=routes)
        first, = runtime.target_candidates_for(reader)
        self.assertEqual(first.questions[0].status, QuestionStatus.UNANSWERED)
        runtime.run_round("response", recipients=routes, peer_understanding=True, dialogue_acts=True)
        self.client.complete.reset_mock()
        earlier, latest = runtime.target_candidates_for(reader)
        self.assertEqual((earlier.message_id, latest.message_id), ("1-epictetus", "2-epictetus"))
        self.assertEqual(earlier.thesis, opening.messages[0].argument.thesis.text)
        self.assertEqual((latest.target_message_id, latest.target_refs, latest.act),
                         ("1-epicurus", ("q1",), "answer_question"))
        self.assertEqual([(m.questions[0].ref_id, m.questions[0].status) for m in (earlier, latest)],
                         [("q1", QuestionStatus.ANSWERED), ("q1", QuestionStatus.UNANSWERED)])
        choice = TargetSelection(earlier.message_id, "Revisit the original challenge.")
        self.assertIs(choice.resolve(runtime.memory_access, reader), opening.messages[0])
        self.assertEqual(runtime.next_round, 3)
        self.client.complete.assert_not_called()
