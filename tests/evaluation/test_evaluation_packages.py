"""Dependency boundaries and saved-run contracts for the evaluation packages."""

import subprocess
import sys
import unittest

from symposion.evaluation.shared.digest import json_digest, request_digest
from symposion.evaluation.shared.rubric import Rubric
from symposion.paths import PACKAGE


class EvaluationPackageTests(unittest.TestCase):
    def test_experiments_import_without_loading_each_other(self):
        # An isolated interpreter catches accidental imports hidden by test discovery.
        script = """
import sys
from importlib import import_module
from pkgutil import iter_modules

package = import_module("symposion.evaluation." + sys.argv[1])
for module in iter_modules(package.__path__, package.__name__ + "."):
    import_module(module.name)
allowed = {sys.argv[1], "shared"}
loaded = {key.split(".")[2] for key in sys.modules if key.startswith("symposion.evaluation.")}
print(sorted(loaded - allowed))
"""
        for package in ("shared", "retrieval", "memory", "topology"):
            with self.subTest(package=package):
                result = subprocess.check_output(
                    [sys.executable, "-B", "-S", "-c", script, package],
                    cwd=PACKAGE.parent, text=True)
                self.assertEqual(result.strip(), "[]")

    def test_retrieval_and_rubric_imports_do_not_load_debate_schedules(self):
        script = """
import sys
from symposion.evaluation.memory import retrieval
from symposion.evaluation.topology import rubric
excluded = ("symposion.evaluation.topology.pilot", "symposion.mas.runner", "symposion.mas.topology")
print([name for name in sys.modules if name.startswith(excluded)])
"""
        output = subprocess.check_output(
            [sys.executable, "-B", "-S", "-c", script], cwd=PACKAGE.parent, text=True)
        self.assertEqual(output.strip(), "[]")

    def test_topology_reports_and_preview_do_not_load_debate_schedules(self):
        script = """
import sys
from symposion.evaluation.topology import costs, dataset, pilot, quality
trials = list(pilot.schedule([{"id": "T01"}], 1))
print(" ".join(trial["topology"] for trial in trials))
print([name for name in sys.modules if name.startswith("symposion.mas.topology")])
"""
        output = subprocess.check_output(
            [sys.executable, "-B", "-S", "-c", script], cwd=PACKAGE.parent, text=True)
        self.assertEqual(output.splitlines(), ["independent decentralized centralized hybrid", "[]"])

    def test_fixed_scores_belong_to_each_experiment(self):
        from symposion.evaluation.memory.rubric import MemoryRubric
        from symposion.evaluation.topology.rubric import Rubric as TopologyRubric

        self.assertEqual(Rubric("s", "contributions", {}).fixed_scores, {})
        opening = TopologyRubric("s", "contributions", {})
        self.assertEqual(opening.fixed_scores["question_quality"]["score"], 0)
        memory = MemoryRubric("s", "debate_memory", {})
        self.assertEqual({k: v["score"] for k, v in memory.fixed_scores.items()},
                         {"belief_revision": None, "memory_relevance": None, "groundedness": None})

    def test_manifest_and_judge_fingerprints_preserve_saved_encodings(self):
        # Captured with the pre-split manifest and judge implementations.
        data = {"z": "德性", "a": [1, 2]}
        reordered = {"a": [1, 2], "z": "德性"}
        self.assertEqual(json_digest(data), "d670f567db34b770020b5e9efa99933ce8ff25c7a62de59b4be3cb20a970dd6e")
        self.assertEqual(json_digest(data), json_digest(reordered))
        first, second = (("sample", "s1"), data), (("sample", "s2"), {"b": "hi"})
        saved = "52c1ab89425b19a990ef8631ca04ecdd290317d0c95e39c9fe0b5d85618b8663"
        self.assertEqual(request_digest([first, second]), saved)
        self.assertNotEqual(request_digest([second, first]), saved)
        self.assertNotEqual(request_digest([(first[0], reordered), second]), saved)
