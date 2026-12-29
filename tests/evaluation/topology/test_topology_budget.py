import json
from unittest.mock import patch

from symposion.cli import main
from symposion.evaluation.topology import budget as topology_budget, costs as topology_costs
from symposion.evaluation.topology.dataset import build_dataset
from symposion.evaluation.topology.pilot import TOPOLOGIES
from symposion.models.client import ModelClient

from tests.fixtures.debates import structured_call
from tests.fixtures.topology_evaluation import TopologyTestCase


class TopologyBudgetTests(TopologyTestCase):
    def test_equal_budget_counts_both_openings_and_reused_chair(self):
        self.build_pilot()
        self.freeze_pilot()
        args = self.args + ["--communication-ablation", "--token-budget", "60", "--live"]
        calls = self.ablation_calls()
        with patch.object(ModelClient, "complete", side_effect=calls) as complete:
            main(args)
            main(args + ["--resume"])
            with self.assertRaises(SystemExit):
                main(args + ["--resume", "--token-budget", "70"])
        self.assertEqual(complete.call_count, 9)
        report, trials = topology_costs.analyze(self.out)
        self.assertEqual([t["completed"] for t in trials], [True, True, False, False])
        self.assertEqual(report["shared_chair"]["tokens"], 17)
        self.assertEqual([t["standalone"]["tokens"] for t in trials], [12, 12, 29, 29])
        for t in trials[2:]:
            self.assertEqual(t["budget_stop"], "over_limit")
            result = json.loads((self.out / t["transcript"]).read_text().splitlines()[-1])["result"]
            self.assertIsNone(result["answer"])
            self.assertEqual(result["metrics"]["calls"][0]["input_tokens"], 4)
        counts = build_dataset(self.out, self.root, self.out.parent / "samples")
        self.assertEqual(counts["interactions"], 6)
        with self.assertRaisesRegex(ValueError, "original budget"):
            topology_budget.analyze(self.out, [70])
        path = self.out / trials[0]["transcript"]
        rows = list(map(json.loads, path.read_text().splitlines()))
        rows[2]["result"]["metrics"]["calls"][0]["input_tokens"] += 1
        path.write_text("".join(json.dumps(row) + "\n" for row in rows))
        with self.assertRaisesRegex(ValueError, "Per-call usage"):
            topology_budget.analyze(self.out)

    def test_concurrent_blocks_keep_separate_budgets_and_one_assignment_each(self):
        calls = [c for pos in range(2) for name in TOPOLOGIES[pos:] + TOPOLOGIES[:pos]
                 for c in self.calls(name)]
        with patch.object(ModelClient, "complete", side_effect=calls):
            main(self.args + ["--live", "--probes", "T01", "--repeat", "2"])
        self.freeze_pilot()
        fixtures = self.ablation_calls()

        def respond(request):
            if request["tools"][0]["function"]["name"] == "assign_challenges":
                return fixtures[4]
            data = json.loads(request["messages"][-1]["content"])
            offset = 0 if data["stage"] == "self_critique" else 2
            return fixtures[offset + self.keys.index(data["observations"][0]["passage_id"])]

        args = self.args + ["--communication-ablation", "--token-budget", "65", "--live"]
        with patch.object(ModelClient, "complete", side_effect=respond) as complete:
            main(args + ["--workers", "2"])
            main(args + ["--resume"])
        self.assertEqual(complete.call_count, 18)
        report, trials = topology_budget.analyze(self.out)
        self.assertEqual(report["requests"]["by_kind"]["chair"], {"calls": 2, "tokens": 34})
        self.assertEqual([t["status"] for t in trials], ["completed"] * 8)

    def test_retrospective_budgets_filter_whole_debates_before_matching(self):
        self.build_pilot()
        self.freeze_pilot()
        with patch.object(ModelClient, "complete", side_effect=self.ablation_calls()):
            main(self.args + ["--communication-ablation", "--live"])
        dataset, judge = self.quality_fixture(build=False)
        output = self.out.parent / "comparison"
        main(["evaluate", "topology-budget", "--run", str(self.out), "--budgets", "47", "48", "65",
              "--dataset", str(dataset), "--judge", str(judge), "--output", str(output)])
        results = json.loads((output / "summary.json").read_text())["budgets"]
        self.assertEqual([r["overall"]["completed"] for r in results.values()], [0, 2, 4])
        self.assertEqual(results["48"]["quality"]["eligible_pairs"], 4)
        self.assertFalse(results["48"]["quality"]["contrasts"]["selection"]["scores"])
        self.assertEqual(results["65"]["quality"]["complete_blocks"], 1)
        self.assertEqual(results["65"]["quality"]["contrasts"]["visibility"]["targets_compared"], 2)
        self.assertEqual(len((output / "trials.jsonl").read_text().splitlines()), 12)
        for limits in (None, [0], [50, 50]):
            with self.assertRaisesRegex(ValueError, "positive"):
                topology_budget.analyze(self.out, limits)

    def test_budget_blocks_remaining_requests_when_usage_is_missing(self):
        self.build_pilot()
        self.freeze_pilot()
        calls = self.ablation_calls()
        del calls[0]["usage"]
        with patch.object(ModelClient, "complete", side_effect=calls[:1] + calls[2:]) as complete:
            main(self.args + ["--communication-ablation", "--token-budget", "100", "--live"])
        self.assertEqual(complete.call_count, 8)
        report, trials = topology_budget.analyze(self.out)
        self.assertIsNone(trials[0]["standalone_tokens"])
        self.assertEqual(trials[0]["status"], "unknown_usage")
        self.assertEqual(report["budgets"]["100"]["overall"]["completed"], 3)
        self.assertIsNone(report["budgets"]["100"]["overall"]["mean_tokens"])

    def test_budget_exhausted_at_opening_never_contacts_provider(self):
        self.build_pilot()
        self.freeze_pilot()
        with patch.object(ModelClient, "complete") as complete:
            main(self.args + ["--communication-ablation", "--token-budget", "36", "--live"])
            complete.assert_not_called()
        report, trials = topology_costs.analyze(self.out)
        self.assertEqual(report["shared_chair"]["tokens"], 0)
        self.assertTrue(all(t["budget_stop"] == "exhausted" for t in trials))

    def test_budget_includes_repairs_and_accepts_exact_fit(self):
        self.build_pilot()
        self.freeze_pilot()
        calls = self.ablation_calls()
        invalid = structured_call("No question", self.keys[0], include_question=False)
        invalid["usage"] = dict(prompt_tokens=4, completion_tokens=2)
        # The repair reaches 48 exactly. No call for the second speaker or chaired replies.
        calls = [invalid, calls[0], *calls[2:5]]
        with patch.object(ModelClient, "complete", side_effect=calls) as complete:
            main(self.args + ["--communication-ablation", "--token-budget", "48", "--live"])
        self.assertEqual(complete.call_count, 5)
        _, trials = topology_costs.analyze(self.out)
        self.assertEqual([t["budget_stop"] for t in trials], ["exhausted", None, "over_limit", "over_limit"])
        rows = (self.out / trials[0]["transcript"]).read_text().splitlines()
        self.assertEqual(len(json.loads(rows[2])["result"]["metrics"]["calls"]), 2)
        self.assertTrue(json.loads(rows[2])["result"]["metrics"]["recovered"])
        self.assertEqual(json.loads(rows[3])["result"]["metrics"]["llm_calls"], 0)
