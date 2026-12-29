"""Offline debate retrieval scores and failure attribution."""

import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import replace
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from symposion.cli import main
from symposion.evaluation.memory import retrieval as evaluator
from symposion.evaluation.memory.dataset import PILOT, load_pilot
from symposion.mas.memory.context_budget import ContextBudget, pack_memory
from symposion.mas.memory.retrieval import build_scope


DEFAULT = ContextBudget(1, 2048)
COMMAND = ["evaluate", "debate-memory-retrieval"]


class DebateMemoryRetrievalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.probes = {p.id: p for p in load_pilot()}

    def test_cli_is_offline_repeatable_and_never_overwrites(self):
        with TemporaryDirectory() as tmp, patch("symposion.models.client.ModelClient.configure") as model:
            path = Path(tmp) / "run"
            command = COMMAND + ["--output", str(path)]
            with redirect_stdout(StringIO()) as output:
                main(command)
            report = json.loads(output.getvalue())
            self.assertEqual(report, json.loads((path / "summary.json").read_text()))
            raw = (path / "per_probe.jsonl").read_text()
            rows = [json.loads(line) for line in raw.splitlines()]
            self.assertEqual((report, rows), evaluator.evaluate(self.probes.values(), DEFAULT))
            model.assert_not_called()
            self.assertEqual(report["probes"], 16)
            self.assertEqual(report["ranked"]["scored"], 13)
            self.assertEqual(report["belief_checks_passed"], 16)
            self.assertEqual(report["integrity_failures"], [])
            self.assertNotIn("Thesis:", raw)
            with redirect_stderr(StringIO()), self.assertRaises(SystemExit) as error:
                main(command)
            self.assertEqual(error.exception.code, 2)
            self.assertEqual(raw, (path / "per_probe.jsonl").read_text())

    def test_invalid_cutoffs_and_probe_ids(self):
        for args in (["--top-k", "0"], ["--window-size", "-1"], ["--max-memory-chars", "0"],
                     ["--probes", "D99"], ["--probes", "D01", "D01"]):
            with self.subTest(args=args), redirect_stderr(StringIO()), self.assertRaises(SystemExit) as error:
                main(COMMAND + args)
            self.assertEqual(error.exception.code, 2)

    def test_labels_reject_foreign_future_duplicate_and_stale_evidence(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.json"
            for edit in (dict(required=["peer_reading/2-epicurus"]), dict(required=["issue/3-epicurus/q1"]),
                         dict(relevant=["issue/1-epictetus/q1"]), dict(current=1), dict(focus="q99"),
                         dict(extra=True)):
                data = json.loads(PILOT.read_text())
                data["debates"][0]["probes"][0].update(edit)
                path.write_text(json.dumps(data))
                with self.subTest(edit=edit), self.assertRaises(ValueError):
                    load_pilot(path)

    def test_publication_round_controls_eligibility_and_joint_attribution(self):
        row = evaluator.assess(self.probes["D01"], DEFAULT)
        self.assertIn("peer_reading/2-epictetus", row["candidates"])
        self.assertNotIn("issue/2-epictetus/q1", row["candidates"])
        origins = row["sources"]["agreement/1-epictetus/p2"]
        self.assertEqual([s["message_id"] for s in origins], ["1-epictetus", "1-epicurus"])
        self.assertEqual(row["beliefs"]["request"], ["2-epictetus/t1"])
        self.assertEqual(row["metrics"]["packed"]["precision"], 2 / 3)
        self.assertTrue(row["metrics"]["packed"]["required_complete"])
        self.assertEqual(evaluator.assess(self.probes["D05"], DEFAULT)["beliefs"]["request"], [])

    def test_paraphrase_and_no_hit_controls_have_separate_denominators(self):
        with redirect_stdout(StringIO()) as output:
            main(COMMAND + ["--probes", "D09", "D10", "D11", "D14"])
        report = json.loads(output.getvalue())
        self.assertEqual(report["packed"]["scored"], 1)
        self.assertEqual(report["packed"]["recall"], 0)
        self.assertEqual(report["misses_by_stage"], {"selection": 1})
        self.assertEqual(report["controls"]["no_hit"], dict(probes=2, ranked_hits=1, packed_hits=1))
        self.assertEqual(report["controls"]["recent_only"]["probes"], 1)
        report, rows = evaluator.evaluate(self.probes.values(), ContextBudget(3, 2048))
        self.assertIsNone(report["packed"]["recall"])
        self.assertTrue(all(not r["packed"] and not r["misses"] for r in rows))

    def test_required_coverage_and_budget_are_distinct_from_relevance(self):
        row = evaluator.assess(self.probes["D03"], ContextBudget(1, 2048, 2))
        self.assertEqual(row["metrics"]["ranked"]["recall"], 2 / 3)
        self.assertTrue(row["metrics"]["packed"]["required_complete"])
        self.assertEqual(row["misses"], {"issue/2-epictetus/q1": "cutoff"})
        row = evaluator.assess(self.probes["D01"], ContextBudget(1, 400))
        self.assertEqual(row["metrics"]["ranked"]["recall"], 1)
        self.assertEqual(row["metrics"]["packed"]["recall"], .5)
        self.assertEqual(row["misses"], {"agreement/1-epictetus/p2": "budget"})
        self.assertLessEqual(row["memory_chars"], 400)
        self.assertFalse(row["errors"])

    def test_long_distractor_can_be_skipped_and_backfilled(self):
        row = evaluator.assess(self.probes["D13"], ContextBudget(1, 400, 1))
        self.assertEqual(row["metrics"]["ranked"]["rr"], 0)
        self.assertEqual(row["metrics"]["packed"]["rr"], 1)
        self.assertEqual(row["backfilled"], ["issue/1-epictetus/q1"])
        self.assertFalse(row["misses"])

    def test_gold_is_independent_of_extraction_and_access(self):
        probe = self.probes["D01"]
        private, shared = evaluator._extract(probe)
        with patch.object(evaluator, "_extract", return_value=(private, ())):
            row = evaluator.assess(probe, DEFAULT)
        self.assertEqual(set(row["misses"].values()), {"extraction"})
        self.assertEqual(row["metrics"]["ranked"]["recall"], 0)
        scope = build_scope(probe.access, probe.context, private, shared, reading=probe.reading)
        with patch.object(evaluator, "build_scope", return_value=replace(scope, shared=())):
            row = evaluator.assess(probe, DEFAULT)
        self.assertEqual(set(row["misses"].values()), {"visibility"})

    def test_foreign_readings_and_obsolete_versions_are_detected_before_packing(self):
        probe = self.probes["D05"]
        private, shared = evaluator._extract(probe)
        scope = build_scope(probe.access, probe.context, private, shared, reading=probe.reading)
        with patch.object(evaluator, "build_scope", return_value=replace(scope, private=private)):
            report, rows = evaluator.evaluate([probe], DEFAULT)
        self.assertIn("peer_reading/2-epicurus", rows[0]["forbidden_hits"])
        self.assertIn("1-epictetus/t1", rows[0]["beliefs"]["stale_as_current"])
        self.assertEqual(report["integrity_failures"], ["D05"])

    def test_wrong_reader_or_missing_qualification_gets_no_credit(self):
        def corrupt(scope, budget, revision):
            items = json.loads(pack_memory(scope, budget, revision))
            items[0]["reader"] = "epicurus"
            items[0]["text"] = items[0]["text"].split("\nQualifications:")[0]
            return json.dumps(items)

        with patch.object(evaluator, "pack_memory", corrupt), redirect_stdout(StringIO()) as output:
            with self.assertRaises(SystemExit) as error:
                main(COMMAND + ["--probes", "D03"])
        self.assertEqual(error.exception.code, 1)
        report = json.loads(output.getvalue())
        self.assertEqual(report["attribution_errors"], 1)
        self.assertEqual(report["forbidden_hits"], 1)
        self.assertEqual(report["misses_by_stage"], {"packing": 1})
        self.assertEqual(report["packed"]["recall"], 2 / 3)

    def test_duplicate_and_wrong_message_local_references_never_inflate_recall(self):
        probe = self.probes["D01"]
        item = probe.evidence["issue/1-epictetus/q1"]
        other = dict(item, sources=[dict(item["sources"][0], message_id="1-epicurus")])
        with patch.object(evaluator, "pack_memory", return_value=json.dumps([item, item, other])):
            row = evaluator.assess(probe, DEFAULT)
        self.assertEqual(row["packed"], ["issue/1-epictetus/q1", None, None])
        self.assertEqual(row["metrics"]["packed"]["recall"], .5)
        self.assertIn("packing", row["errors"])
