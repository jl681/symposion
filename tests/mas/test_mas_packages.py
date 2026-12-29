"""Import contracts for the MAS package split."""

import subprocess
import sys
import unittest

from symposion.paths import PACKAGE


class MasPackageTests(unittest.TestCase):
    def test_argument_exports_share_the_domain_types(self):
        from symposion.domain import argument
        from symposion.mas import argument as original

        for name in original.__all__:
            with self.subTest(name=name):
                self.assertIs(getattr(original, name), getattr(argument, name))

    def test_memory_package_keeps_record_types(self):
        from symposion.mas import memory
        from symposion.mas.memory import records

        self.assertIs(memory.ArgumentRef, records.ArgumentRef)
        self.assertIs(memory.MemoryRecord, records.MemoryRecord)

    def test_runtime_imports_without_loading_adapters(self):
        # Start fresh so unittest discovery cannot hide a new reverse dependency.
        script = """
import sys
from symposion.mas.runtime import OrchestrationRuntime
adapters = ("symposion.mas.persistence", "symposion.mas.topology", "symposion.cli",
            "symposion.web", "symposion.evaluation")
print([name for name in sys.modules if name.startswith(adapters)])
from symposion.mas import runner
from symposion.cli import debate
exports = {"symposion.mas.argument", "symposion.agent.profile", "symposion.agent.turn",
           "symposion.agent.tool_schema"}
print(sorted(exports.intersection(sys.modules)))
"""
        output = subprocess.check_output(
            [sys.executable, "-B", "-S", "-c", script], cwd=PACKAGE.parent, text=True)
        self.assertEqual(output.splitlines(), ["[]", "[]"])
