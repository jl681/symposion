import json
from unittest.mock import patch

from symposion.cli import main
from symposion.evaluation.topology_quality import analyze
from symposion.models.client import ModelClient

from tests.fixtures.topology_evaluation import TopologyTestCase


class TopologyQualityTests(TopologyTestCase):
    def test_offline_paired_quality_and_baseline_ignore_failed_attempts(self):
        dataset, judge = self.quality_fixture()
        output = self.out.parent / "quality"
        args = ["evaluate", "topology-quality", "--dataset", str(dataset), "--judge", str(judge),
                "--output", str(output), "--run", str(self.out)]
        with patch.object(ModelClient, "complete", side_effect=AssertionError("Offline only")):
            main(args)
            with self.assertRaises(SystemExit):
                main(args)
        report = json.loads((output / "summary.json").read_text())
        self.assertEqual((report["paired"], report["complete_blocks"]), (8, 1))
        self.assertEqual((report["judge"]["attempts"], report["judge"]["valid"]), (25, 24))
        self.assertEqual(len((output / "pairs.jsonl").read_text().splitlines()), 8)
        grouped = report["matched"]
        self.assertEqual(grouped["hybrid"]["delta_vs_independent"]["logical_coherence"], 2)
        self.assertEqual(grouped["hybrid"]["changes"]["groundedness"]["improved"], 2)
        self.assertEqual(grouped["independent"]["changes"]["groundedness"]["declined"], 2)
        self.assertEqual(grouped["centralized"]["changes"]["groundedness"]["unchanged"], 2)
        self.assertEqual(set(grouped["independent"]["interactions"]), {"self_critique"})
        self.assertEqual(grouped["hybrid"]["interactions"]["engagement"]["mean"], 2)

    def test_partial_judging_keeps_missing_separate_from_zero(self):
        dataset, judge = self.quality_fixture()
        path = judge / "results.json"
        attempts = json.loads(path.read_text())
        path.write_text(json.dumps([r for r in attempts if r["view"] == "contributions"]))
        report, _ = analyze(dataset, judge)
        self.assertEqual(report["complete_blocks"], 1)
        self.assertEqual(report["all_pairs"]["independent"]["missing_interaction_grades"], 2)
        path.write_text(json.dumps(attempts[:1]))
        report, pairs = analyze(dataset, judge)
        self.assertEqual(report["paired"], 0)
        self.assertTrue(all(r["status"] == "missing_grade" for r in pairs))
        self.assertIsNone(report["matched"]["hybrid"]["delta_vs_independent"]["groundedness"])

    def test_analysis_rejects_wrong_opening_changed_source_or_duplicate_score(self):
        dataset, judge = self.quality_fixture()
        source = self.out / "T01-1-independent.jsonl"
        source.write_text(source.read_text() + "\n")
        with self.assertRaisesRegex(ValueError, "Changed transcript"):
            analyze(dataset, judge, self.out)
        path = dataset / "index.jsonl"
        index = [json.loads(line) for line in path.read_text().splitlines()]
        index[2]["opening_sample_id"] = index[1]["sample_id"]
        path.write_text("".join(json.dumps(r) + "\n" for r in index))
        with self.assertRaisesRegex(ValueError, "mismatched opening"):
            analyze(dataset, judge)
        results = judge / "results.json"
        rows = json.loads(results.read_text())
        results.write_text(json.dumps(rows + rows[-1:]))
        with self.assertRaisesRegex(ValueError, "duplicate judge result"):
            analyze(dataset, judge)
