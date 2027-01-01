import unittest
from dataclasses import replace

from symposion.mas.communication.messages import DebateMessage
from symposion.mas.memory.ownership import MemoryAccess
from symposion.mas.memory.questions import QuestionResponse, QuestionStatus, question_threads
from symposion.mas.memory.records import ArgumentRef
from tests.fixtures.questions import publication


class QuestionThreadTests(unittest.TestCase):
    def test_open_question_collects_every_visible_response_in_stable_order(self):
        # A synthetic three-speaker log exercises fan-out without changing the scheduler.
        a = publication("a", ("b", "c"), questions=(("x2", "all"), ("q1", "b")))
        b = publication("b", ("a",), questions=(("x2", "a"),))
        c = publication("c", ("a",))
        responses = (
            publication("a", ("b",), target=(b, "p1"), act="clarify",
                        questions=(("q1", "b"),)),
            publication("b", ("a",), target=(a, "x2"), act="answer_question"),
            publication("c", ("a",), target=(a, "x2"), act="defer"),
        )
        access = MemoryAccess("owner", "debate", ("a", "b", "c"), "decentralized", 3,
                              (a, b, c, *responses))
        threads = question_threads(access, "a")
        self.assertEqual(threads, question_threads(replace(access, completed=access.completed[::-1]), "a"))
        self.assertEqual([t.ref for t in threads], [
            ArgumentRef("1-a", "x2"), ArgumentRef("1-a", "q1"),
            ArgumentRef("1-b", "x2"), ArgumentRef("2-a", "q1")])
        self.assertEqual(threads[0].responses, (
            QuestionResponse("2-b", "b", 2, "answer_question"),
            QuestionResponse("2-c", "c", 2, "defer")))
        self.assertEqual(threads[0].status, QuestionStatus.ANSWERED)
        self.assertEqual([t.status for t in threads[1:]], [QuestionStatus.UNANSWERED] * 3)
        self.assertFalse(any(t.responses for t in threads[1:]))
        for actor, status in (("b", QuestionStatus.ANSWERED), ("c", QuestionStatus.RESPONDED)):
            visible = question_threads(access, actor)
            self.assertEqual([r.sender_id for r in visible[0].responses], [actor])
            self.assertEqual(visible[0].status, status)
        self.assertEqual(len(question_threads(access, "c")), 2)
        for actor in ("user", "unknown", "chair"):
            self.assertEqual(question_threads(access, actor), ())

    def test_clarification_opens_an_independent_question_with_the_same_local_id(self):
        a = publication("a", ("b",), questions=(("q1", "b"),))
        b = publication("b", ("a",), questions=(("q1", "a"),),
                        target=(a, "q1"), act="clarify")
        reply = publication("a", ("b",), target=(b, "q1"), act="answer_question")
        access = MemoryAccess("owner", "debate", ("a", "b"), "decentralized", 4, (a, b, reply))
        original, follow_up = question_threads(access, "b")
        self.assertEqual(original.ref, ArgumentRef("1-a", "q1"))
        self.assertEqual(original.responses, (QuestionResponse("2-b", "b", 2, "clarify"),))
        self.assertEqual(original.status, QuestionStatus.RESPONDED)
        self.assertEqual(follow_up.ref, ArgumentRef("2-b", "q1"))
        self.assertEqual(follow_up.responses, (QuestionResponse("3-a", "a", 3, "answer_question"),))
        self.assertEqual(follow_up.status, QuestionStatus.ANSWERED)

    def test_unmarked_questions_and_free_text_are_ignored_and_no_act_is_inferred(self):
        a = publication("a", ("b",), questions=(("q1", None), ("x1", "b"), ("q2", "user")))
        b = DebateMessage("1-b", 1, "b", ("a",), "opening", "Why?")
        reply = publication("b", ("a",), target=(a, "x1"))
        access = MemoryAccess("owner", "debate", ("a", "b"), "decentralized", 3, (a, b, reply))
        direct, user = question_threads(access, "a")
        self.assertEqual(direct.ref, ArgumentRef("1-a", "x1"))
        self.assertEqual(direct.responses, (QuestionResponse("2-b", "b", 2, None),))
        self.assertEqual(direct.status, QuestionStatus.RESPONDED)
        self.assertEqual((user.addressed_to, user.responses), ("user", ()))
        self.assertEqual(user.status, QuestionStatus.UNANSWERED)
        for invalid in ("q1", "q2"):
            with self.assertRaisesRegex(ValueError, "inaccessible"):
                replace(access, completed=(a, b, replace(reply, target_refs=(invalid,))))
