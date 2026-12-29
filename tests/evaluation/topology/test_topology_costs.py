import json
from unittest.mock import patch

from symposion.cli import main
from symposion.evaluation.topology import costs as topology_costs
from symposion.evaluation.topology.pilot import TOPOLOGIES
from symposion.models.client import ModelClient

from tests.fixtures.responses import response
from tests.fixtures.topology_evaluation import TopologyTestCase


class TopologyCostTests(TopologyTestCase):
    def test_cost_report_joins_verified_quality_and_accounts_for_rejected_judgments(self):
        dataset, judge = self.quality_fixture()
        output = self.out.parent / "costs"
        args = ["evaluate", "topology-costs", "--run", str(self.out), "--dataset", str(dataset),
                "--judge", str(judge), "--output", str(output), "--rates", "1", "2", "3",
                "--judge-rates", "2", "3", "4"]
        with patch.object(ModelClient, "complete", side_effect=AssertionError("Offline only")):
            main(args)
            with self.assertRaises(SystemExit):
                main(args)
        report = json.loads((output / "summary.json").read_text())
        trials = list(map(json.loads, (output / "trials.jsonl").read_text().splitlines()))
        self.assertEqual(len(trials), 4)
        self.assertTrue(all(t["quality_matched"] for t in trials))
        self.assertEqual(report["overall"]["all_attempts"]["total"]["llm_calls"], 50)
        group = report["by_topology"]["hybrid"]
        self.assertEqual(group["matched"]["total"]["tokens"], 89)
        self.assertEqual(group["matched"]["stages"]["chair"]["mean_tokens"], 17)
        self.assertEqual(group["matched"]["stages"]["second_round"]["mean_tokens"], 36)
        self.assertEqual(group["quality_comparison"]["mean_delta"]["groundedness"], 1)
        self.assertIsNone(group["cost_per_completion"])  # No cache split in this debate fixture.
        self.assertEqual(report["judge"]["valid"], 24)
        self.assertEqual(report["judge"]["total"]["tokens"], 325)
        self.assertEqual(report["judge"]["rejected"]["tokens"], 13)
        self.assertAlmostEqual(report["judge"]["total"]["estimated_cost"], 25 * 38 / 1_000_000)
        self.assertEqual(report["judge"]["total"]["cache_hit_rate"], 0.4)

    def test_judge_transport_failure_preserves_measured_subtotal(self):
        dataset, judge = self.quality_fixture()
        results = judge / "results.json"
        rows = json.loads(results.read_text())
        rows[0].update(error_type="request", error="DNS failure")
        rows[0]["metrics"].update(request_errors=1, input_tokens=None, output_tokens=None,
                                  cache_hits=None, cache_misses=None)
        results.write_text(json.dumps(rows))
        report, _ = topology_costs.analyze(self.out, dataset=dataset, judge=judge)
        self.assertIsNone(report["judge"]["total"]["tokens"])
        self.assertEqual(report["judge"]["total"]["llm_calls"], 25)
        self.assertEqual(report["judge"]["reported_usage"]["tokens"], 24 * 13)

    def test_costs_keep_ungraded_debates_out_of_quality_comparison_only(self):
        dataset, judge = self.quality_fixture()
        results = judge / "results.json"
        results.write_text(json.dumps(json.loads(results.read_text())[:1]))
        report, _ = topology_costs.analyze(self.out, dataset=dataset, judge=judge)
        hybrid = report["by_topology"]["hybrid"]
        self.assertEqual(hybrid["matched"]["trials"], 1)
        self.assertEqual(hybrid["quality_comparison"]["pairs"], 0)
        self.assertIsNone(hybrid["quality_comparison"]["mean_tokens"])

    def test_costs_amortize_failed_assignment_without_counting_skipped_replies(self):
        calls = [call for name in TOPOLOGIES for call in self.calls(name)]
        calls += self.calls("decentralized") + self.calls("centralized")[:6]
        rejected = response("assign_challenges", reason="missing")
        rejected["usage"] = dict(prompt_tokens=12, completion_tokens=5)
        calls += [rejected] + self.calls("hybrid") + self.calls("independent")
        with patch.object(ModelClient, "complete", side_effect=calls):
            main(self.args + ["--live", "--probes", "T01", "--repeat", "2"])
        report, trials = topology_costs.analyze(self.out)
        self.assertEqual(len(trials), 8)
        self.assertEqual(report["overall"]["matched"]["trials"], 4)
        group = report["by_topology"]["centralized"]
        self.assertEqual(group["completion_rate"], 0.5)
        self.assertEqual(group["completed"]["mean_tokens"], 89)
        self.assertEqual(group["failed"]["stages"]["second_round"]["llm_calls"], 0)
        self.assertEqual(group["failure_stages"], {"assignment": 1})
        self.assertEqual(group["tokens_per_completion"], 89 + 36 + 17)
        self.assertEqual(report["overall"]["completed"]["trials"], 7)

    def test_costs_validate_cache_schedule_summary_and_rates(self):
        self.build_pilot()
        for kwargs in ({"rates": [0, -1, 2]}, {"rates": [0, 1, float("inf")]},
                       {"judge_rates": [1, 2, 3]}, {"dataset": self.out}):
            with self.assertRaises(ValueError):
                topology_costs.analyze(self.out, **kwargs)
        transcript = self.out / "T01-1-independent.jsonl"
        rows = list(map(json.loads, transcript.read_text().splitlines()))
        metrics = rows[0]["result"]["metrics"]
        metrics.update(cache_hits=20, cache_misses=4)
        transcript.write_text("".join(json.dumps(r) + "\n" for r in rows))
        with self.assertRaisesRegex(ValueError, "Cache split"):
            topology_costs.analyze(self.out)
        metrics.update(cache_hits=8, output_tokens=999)
        transcript.write_text("".join(json.dumps(r) + "\n" for r in rows))
        with self.assertRaisesRegex(ValueError, "pilot summary"):
            topology_costs.analyze(self.out)
        transcript.write_text(json.dumps(rows[0]))
        with self.assertRaisesRegex(ValueError, "stage count"):
            topology_costs.analyze(self.out)
