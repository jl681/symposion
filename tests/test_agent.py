import unittest

from symposion.agent.actions import Read
from symposion.agent.demo import MILL, QUESTION, mill_demo
from symposion.agent.runtime import run


class AgentTests(unittest.TestCase):
    def test_read_then_answer(self):
        state, answer = run(QUESTION, mill_demo, MILL, max_steps=2)
        self.assertEqual(len(state.observations), 1)
        self.assertEqual(state.observations[0].text, MILL[answer.citation])

    def test_corpus_membership_does_not_prove_access(self):
        _, answer = run(QUESTION, mill_demo, MILL)
        with self.assertRaisesRegex(ValueError, "Unread citation"):
            run(QUESTION, lambda state: answer, MILL)

    def test_unknown_passage(self):
        with self.assertRaisesRegex(ValueError, "Unknown passage"):
            run(QUESTION, lambda state: Read("missing"), MILL)

    def test_repeated_reads_are_bounded(self):
        with self.assertRaisesRegex(RuntimeError, "budget exhausted"):
            run(QUESTION, lambda state: Read(next(iter(MILL))), MILL)
