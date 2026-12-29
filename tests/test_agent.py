import subprocess
import sys
import unittest
from importlib import import_module

from symposion.agent.actions import Read
from symposion.agent.demo import MILL, QUESTION, mill_demo
from symposion.agent.runtime import run
from symposion.paths import PACKAGE


class AgentTests(unittest.TestCase):
    def test_shared_exports_retain_their_identity(self):
        for old, new, symbol in (
            ("actions", "domain.turn", "Answer"),
            ("turn", "domain.turn", "Turn"),
            ("profile", "domain.profile", "AgentProfile"),
            ("tool_schema", "models.tool_schema", "tool"),
        ):
            with self.subTest(symbol=symbol):
                legacy = import_module(f"symposion.agent.{old}")
                current = import_module(f"symposion.{new}")
                self.assertIs(getattr(legacy, symbol), getattr(current, symbol))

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

    def test_cli_and_debate_run_without_chat_memory_or_embedding_imports(self):
        script = """
import sys
from contextlib import redirect_stdout
from io import StringIO
from unittest.mock import Mock
from symposion.cli import main
from symposion.domain.profile import EPICTETUS_PROFILE, EPICURUS_PROFILE
from symposion.knowledge.corpus import Corpus
from symposion.mas.runner import demo
from symposion.mas.runtime import OrchestrationRuntime, Participant
from symposion.paths import PACKAGE

roster = [Participant(p, Corpus(PACKAGE / "data" / p.agent_id))
          for p in (EPICTETUS_PROFILE, EPICURUS_PROFILE)]
runtime = OrchestrationRuntime("Pain?", roster, Mock(model="fixture"), topology="independent")
with redirect_stdout(StringIO()):
    main(["search", "opinion", "--top-k", "1"])
    result = runtime.run_round("opening", script_for=lambda context: demo, final=True)
if not result.complete:
    raise RuntimeError(result.results)
excluded = ("symposion.memory", "symposion.legacy_chat", "symposion.models.embeddings",
            "agent_memory_lab", "sentence_transformers", "torch")
print([name for name in sys.modules if name.startswith(excluded)])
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
