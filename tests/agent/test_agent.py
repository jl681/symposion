import subprocess
import sys
import unittest

from symposion.agent.actions import Answer, Read
from symposion.agent.runtime import run
from symposion.cli.policy import MILL, QUESTION
from symposion.paths import PACKAGE

from tests import CHECKOUT


class AgentTests(unittest.TestCase):
    def test_shared_exports_retain_their_identity(self):
        from symposion import agent
        from symposion.agent import profile, tool_schema, turn
        from symposion.domain import profile as profiles, turn as turns
        from symposion.models import tool_schema as schema

        self.assertIs(agent.Answer, turns.Answer)
        self.assertIs(Answer, turns.Answer)
        for public, source in ((profile, profiles), (turn, turns), (tool_schema, schema)):
            for name in public.__all__:
                with self.subTest(module=public.__name__, symbol=name):
                    self.assertIs(getattr(public, name), getattr(source, name))

    def test_single_agent_imports_without_orchestration(self):
        # Isolate the check from modules already imported by unittest discovery.
        script = """
import sys
from symposion.agent import philosopher
from symposion.cli import chat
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
from symposion.cli import main
from symposion.domain.profile import EPICTETUS_PROFILE, EPICURUS_PROFILE
from symposion.knowledge.corpus import Corpus
sys.path.insert(0, sys.argv[1])
from tests.fixtures.model import local_model
from symposion.mas.runtime import OrchestrationRuntime, Participant
from symposion.paths import PACKAGE

roster = [Participant(p, Corpus(PACKAGE / "data" / p.agent_id))
          for p in (EPICTETUS_PROFILE, EPICURUS_PROFILE)]
client = local_model()
runtime = OrchestrationRuntime("Pain?", roster, client, topology="independent")
with redirect_stdout(StringIO()):
    main(["search", "opinion", "--top-k", "1"])
    result = runtime.run_round("opening", final=True)
if not result.complete:
    raise RuntimeError(result.results)
excluded = ("symposion.memory", "symposion.legacy_chat", "symposion.models.embeddings",
            "agent_memory_lab", "sentence_transformers", "torch")
print([name for name in sys.modules if name.startswith(excluded)])
"""
        modules = subprocess.check_output(
            [sys.executable, "-B", "-S", "-c", script, str(CHECKOUT)], cwd=PACKAGE.parent, text=True)
        self.assertEqual(modules.strip(), "[]")

    def test_read_then_answer(self):
        key = next(iter(MILL))
        steps = iter((Read(key), Answer("", "Interpretation", "", (key,))))
        state, answer = run(QUESTION, lambda state: next(steps), MILL, max_steps=2)
        self.assertEqual(len(state.observations), 1)
        self.assertEqual(state.observations[0].text, MILL[answer.citation])

    def test_corpus_membership_does_not_prove_access(self):
        answer = Answer("", "Interpretation", "", tuple(MILL))
        with self.assertRaisesRegex(ValueError, "Unread citation"):
            run(QUESTION, lambda state: answer, MILL)

    def test_unknown_passage(self):
        with self.assertRaisesRegex(ValueError, "Unknown passage"):
            run(QUESTION, lambda state: Read("missing"), MILL)

    def test_repeated_reads_are_bounded(self):
        with self.assertRaisesRegex(RuntimeError, "budget exhausted"):
            run(QUESTION, lambda state: Read(next(iter(MILL))), MILL)
