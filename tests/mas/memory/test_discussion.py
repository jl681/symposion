"""Discussion state is a projection of committed and visible public acts."""

import unittest
from dataclasses import replace

from symposion.mas.deliberation.targets import target_candidates
from symposion.mas.memory.discussion import discussion_state
from symposion.mas.memory.ownership import MemoryAccess
from symposion.mas.memory.records import ArgumentRef
from tests.fixtures.questions import publication


def access(*messages):
    return MemoryAccess("owner", "trial", ("a", "b", "c"), "decentralized",
                        max(m.round_id for m in messages) + 1, messages, explicit_targets=True)


def review(answer, act, n, focus="p1"):
    action = publication("a", ("b",), target=(answer, focus), act=act)
    return replace(action, id=f"{n}-a", round_id=n)


class DiscussionTests(unittest.TestCase):
    def setUp(self):
        self.ask = publication("a", ("b",), questions=(("q1", "b"), ("q2", "user")))
        self.answer = publication("b", ("a",), target=(self.ask, "q1"), act="answer_question",
                                  questions=(("q1", "a"),))

    def test_only_explicit_acceptance_settles_the_question_and_objection_reopens_it(self):
        agree = review(self.answer, "agree", 3)
        accept = review(self.answer, "accept_answer", 4)
        challenge = review(self.answer, "object", 5)
        messages = [self.ask, self.answer, agree, accept, challenge, review(self.answer, "agree", 6)]
        for n, resolution in enumerate(["open", "open", "resolved", "disputed", "open"], 2):
            with self.subTest(through=n):
                snapshot = access(*messages[:n])
                state = discussion_state(snapshot, "b")
                original, user, newer = state.questions
                self.assertEqual((original.status, original.resolution), ("answered", resolution))
                self.assertEqual(len(original.reviews), n - 2)
                self.assertEqual([q.resolution for q in (user, newer)], ["open", "open"])
                self.assertEqual(target_candidates(snapshot, "b")[0].questions[0].resolution, resolution)
                self.assertEqual(bool(state.disagreements), n == 5)
                self.assertEqual(state, discussion_state(access(*reversed(messages[:n])), "a"))
        self.assertIsNone(state.original_question(self.answer, "b"))
        self.assertEqual(state.original_question(self.answer, "a"), original)

    def test_asking_for_clarification_creates_a_separate_link_not_an_answer(self):
        clarify = publication("b", ("a",), target=(self.ask, "q1"), act="clarify",
                              questions=(("q1", "a"), ("q2", "user")))
        answer = publication("a", ("b",), target=(clarify, "q1"), act="answer_question")
        accept = publication("b", ("a",), target=(answer, "p1"), act="accept_answer")
        snapshot = access(self.ask, clarify, answer, accept)
        state = discussion_state(snapshot, "b")
        parent, _, child, user = state.questions
        self.assertEqual((parent.status, parent.resolution), ("responded", "open"))
        self.assertEqual((child.clarifies, child.resolution), (parent.ref, "resolved"))
        self.assertIsNone(user.clarifies)
        self.assertEqual(state.question_progress("1-a", "q1")["clarifications"], [
            dict(message_id="2-b", ref_id="q1", text="Why?", status="answered", resolution="resolved")])
        self.assertEqual(target_candidates(snapshot, "a")[0].questions[0].clarifies, parent.ref)

    def test_acceptance_cannot_target_a_deferral_a_follow_up_or_someone_elses_answer(self):
        accepted = review(self.answer, "accept_answer", 3)
        for target, action in ((replace(self.answer, act="defer"), accepted),
                               (self.answer, replace(accepted, target_refs=("q1",))),
                               (self.answer, replace(accepted, target_message_id=self.ask.id))):
            with self.assertRaises(ValueError):
                access(self.ask, target, action)
        ask = replace(self.ask, recipient_ids=("b", "c"))
        answer = replace(self.answer, recipient_ids=("a", "c"))
        with self.assertRaisesRegex(ValueError, "original questioner"):
            access(ask, answer, replace(accepted, id="3-c", sender_id="c"))

    def test_an_invisible_acceptance_and_an_objection_to_another_answer_are_independent(self):
        ask = replace(self.ask, recipient_ids=("b", "c"))
        answer = replace(self.answer, recipient_ids=("a", "c"))
        other = replace(answer, id="3-b", round_id=3)
        snapshot = access(ask, answer, other, review(answer, "accept_answer", 4),
                          review(other, "object", 5))
        self.assertEqual(discussion_state(snapshot, "a").questions[0].resolution, "resolved")
        hidden = discussion_state(snapshot, "c")
        self.assertEqual(hidden.questions[0].resolution, "open")
        self.assertEqual((hidden.questions[0].reviews, hidden.disagreements), ((), ()))
        self.assertEqual(discussion_state(snapshot, "outsider").questions, ())

    def test_persistence_requires_linked_objections_in_distinct_rounds(self):
        first = review(self.answer, "object", 3)
        counter = publication("b", ("a",), target=(first, "p1"), act="object")
        repeated = review(self.answer, "object", 5)
        different = review(self.answer, "object", 6, "i1")
        snapshot = access(self.ask, self.answer, first, counter, repeated, different)
        chain, separate = discussion_state(snapshot, "a").disagreements
        self.assertEqual(chain.focus, ArgumentRef("2-b", "p1"))
        self.assertEqual(chain.objection_ids, ("3-a", "4-b", "5-a"))
        self.assertTrue(chain.persistent)
        self.assertFalse(separate.persistent)
        candidate = target_candidates(snapshot, "a")[0]
        self.assertEqual((candidate.contested_refs, candidate.repeated_refs), (("p1", "i1"), ("p1",)))
        after = access(*snapshot.completed, review(self.answer, "accept_answer", 7))
        remaining, = discussion_state(after, "a").disagreements
        self.assertEqual(remaining.focus, ArgumentRef("3-a", "p1"))
        self.assertEqual(remaining.objection_ids, ("4-b",))
        self.assertFalse(remaining.persistent)
