import subprocess
import sys
import unittest
from importlib import import_module

from symposion.paths import PACKAGE


class MemoryPackageTests(unittest.TestCase):
    def test_memory_loads_without_agent_or_orchestrator(self):
        script = """
import sys
from symposion.memory import embedding_cache, extraction, history, intent, retrieval, storage, structured

print([name for name in sys.modules if name.startswith(("symposion.agent", "symposion.mas"))])
"""
        modules = subprocess.check_output(
            [sys.executable, "-B", "-S", "-c", script], cwd=PACKAGE.parent, text=True)
        self.assertEqual(modules.strip(), "[]")

    def test_legacy_imports_share_implementations(self):
        for old, new, symbol in (
            ("memory", "memory.history", "select_history"),
            ("structured_memory", "memory.structured", "Memory"),
            ("memory_extractor", "memory.extraction", "extract_memories"),
            ("semantic_retrieval", "memory.retrieval", "retrieve_memories"),
            ("embedding_cache", "memory.embedding_cache", "CachedEncoder"),
            ("storage", "memory.storage", "SessionStore"),
            ("actions", "memory.intent", "RecallMemory"),
            ("actions", "domain.turn", "Answer"),
            ("turn", "domain.turn", "Turn"),
            ("profile", "domain.profile", "AgentProfile"),
            ("tool_schema", "models.tool_schema", "tool"),
        ):
            with self.subTest(symbol=symbol):
                legacy = import_module(f"symposion.agent.{old}")
                current = import_module(f"symposion.{new}")
                self.assertIs(getattr(legacy, symbol), getattr(current, symbol))
