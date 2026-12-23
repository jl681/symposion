import subprocess
import sys
import unittest

from symposion.agent.actions import Read
from symposion.agent.demo import MILL, QUESTION, mill_demo
from symposion.agent.runtime import run
from symposion.paths import PACKAGE


class AgentTests(unittest.TestCase):
    def test_single_agent_imports_without_orchestration(self):
        # Isolate the check from modules already imported by unittest discovery.
        script = """
import sys
from symposion.agent import chat, philosopher
from symposion.agent.actions import Argument
from symposion.domain.argument import Argument as SharedArgument

if Argument is not SharedArgument:
    raise RuntimeError("Expected the shared argument graph")
print([name for name in sys.modules if name.startswith("symposion.mas")])
"""
        modules = subprocess.check_output(
            [sys.executable, "-B", "-S", "-c", script], cwd=PACKAGE.parent, text=True)
        self.assertEqual(modules.strip(), "[]")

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
