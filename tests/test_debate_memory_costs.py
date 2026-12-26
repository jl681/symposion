"""Audit generation and blind grades offline on matched speaker turns."""

import json
from dataclasses import replace
from unittest.mock import patch

from symposion.cli import main
from symposion.evaluation import debate_memory_ablation as ablation, debate_memory_costs as costs
from symposion.evaluation import debate_memory_judge as judge
from symposion.evaluation.debate_prefix import freeze
from symposion.evaluation.topology_fixed import _digest
from symposion.models.client import ModelClient
from tests.fixtures.debate_memory import DEFAULT, DebateMemoryTestCase, response, scores
from tests.fixtures.debates import structured_call


class DebateMemoryCostsTests(DebateMemoryTestCase):
    def setUp(self):
        super().setUp()
        self.grades = self.path.parent / "grades"
        self.judge = replace(self.model, model="fixture-judge")

    def generate(self, cases=None, replies=None, repeat=1):
        with patch.object(ModelClient, "complete", side_effect=replies or self.reply):
            ablation.run(cases or self.cases[:1], self.model, self.output, live=True, repeat=repeat)

    def test_failed_generation_costs_and_corrections_count_once_without_judge(self):
        bad = structured_call("Wrong source", "unread_s1", ["p1"])
        bad["usage"] = dict(prompt_tokens=5, completion_tokens=1, prompt_cache_hit_tokens=2,
                            prompt_cache_miss_tokens=3)
        good = self.reply(ablation._request(self.cases[0], "recall", self.model))
        good["usage"].update(prompt_cache_hit_tokens=3, prompt_cache_miss_tokens=7)
        self.generate(replies=[bad, bad, bad, good, good])
        report, pairs = costs.analyze(self.output, rates=[1, 2, 3])
        self.assertIsNone(report["judge"])
        self.assertEqual(report["coverage"]["statuses"], dict(generation_failed=1, unjudged=2))
        self.assertFalse(pairs[0]["answered"])
        all_turns = report["generation"]
        self.assertEqual((all_turns["recovered"], all_turns["corrections"]), (1, 2))
        self.assertEqual(all_turns["failed_usage"]["tokens"], 12)
        self.assertEqual(all_turns["tokens_per_completion"], 46 / 2)
        self.assertEqual(all_turns["total"]["llm_calls"], 5)
        self.assertEqual(all_turns["total"]["cache_hits"], 12)
        self.assertEqual(all_turns["total"]["estimated_cost"], (12 + 23*2 + 11*3) / 1e6)
        self.assertIsNone(report["groups"]["full"]["cost_per_completion"])
        self.assertEqual(report["groups"]["window"]["total"]["input_per_call"], 7.5)
        comparison = report["comparisons"]["recall_vs_window"]
        self.assertEqual(comparison["answered_pairs"], 1)
        self.assertEqual(comparison["single_call_cost_delta"]["pairs"], 0)
        self.assertEqual(comparison["all_cost_delta"]["mean_tokens"], -6)
        self.assertEqual(comparison["dimensions"], {})

    def test_rotation_repeated_prefix_missing_grades_and_applicable_scores(self):
        self.generate(repeat=3)
        jobs, index = judge.schedule(self.output)
        by_id = {v["sample_id"]: k for k, v in index.items()}
        replies = []
        for (_, sid), (rubric, _) in jobs.items():
            name = by_id[sid]
            if name in ("P01-2-full.json", "P01-3-window.json"):
                replies.extend([response({}), response({})])
                continue
            grade = scores(rubric)
            if name == "P01-1-recall.json":
                grade["continuity"]["score"] = 2
            if name == "P01-2-recall.json":
                grade["continuity"]["score"] = 0
            sample = response(grade)
            sample["usage"].update(prompt_cache_hit_tokens=80, prompt_cache_miss_tokens=20)
            replies.append(sample)
        with patch.object(ModelClient, "complete", side_effect=replies):
            judge.run(self.output, self.judge, self.grades, live=True)
        report, pairs = costs.analyze(self.output, judge=self.grades, judge_rates=[1, 2, 3])
        self.assertEqual([p["iteration"] for p in pairs], [1, 2, 3])
        self.assertEqual(report["coverage"]["graded_triplets"], 1)
        self.assertEqual(report["coverage"]["statuses"], dict(graded=7, judge_failed=2))
        comparison = report["comparisons"]["recall_vs_window"]
        self.assertEqual(comparison["graded_cost_delta"]["pairs"], 2)
        self.assertEqual(comparison["dimensions"]["continuity"],
                         dict(pairs=2, mean_delta=0, wins=1, losses=1, ties=0))
        self.assertEqual(comparison["triplet_dimensions"]["continuity"]["mean_delta"], 1)
        self.assertEqual(report["generation"]["total"]["tokens"], 9 * 14)
        self.assertEqual(report["judge"]["total"]["tokens"], 11 * 130)
        self.assertEqual(report["judge"]["rejected_usage"]["tokens"], 4 * 130)
        self.assertIsNone(report["judge"]["cost_per_grade"])  # Rejected calls lack cache data.

    def test_no_hit_controls_fixed_na_and_separate_judge_pricing(self):
        self.write_rows(self.source(False))
        self.generate(cases=freeze(self.path, 2, DEFAULT)[:1])
        jobs, _ = judge.schedule(self.output)
        sample = response(scores(next(iter(jobs.values()))[0]))
        sample["usage"].update(prompt_cache_hit_tokens=60, prompt_cache_miss_tokens=40)
        with patch.object(ModelClient, "complete", return_value=sample):
            judge.run(self.output, self.judge, self.grades, live=True)
        report, _ = costs.analyze(self.output, judge=self.grades, judge_rates=[1, 2, 3])
        self.assertEqual(report["comparisons"], {})
        self.assertEqual(report["coverage"]["controls"], 1)
        dims = report["controls"]["recall_vs_window"]["dimensions"]
        self.assertEqual(dims["continuity"]["ties"], 1)
        for name in ("belief_revision", "memory_relevance"):
            self.assertEqual(dims[name]["pairs"], 0)
            self.assertIsNone(dims[name]["mean_delta"])
        self.assertAlmostEqual(report["judge"]["cost_per_grade"], (60 + 40*2 + 30*3) / 1e6)
        self.assertIsNone(report["generation"]["cost_per_completion"])

    def test_unknown_usage_and_partial_judgments_stay_visible_in_offline_cli(self):
        good = self.reply(ablation._request(self.cases[0], "recall", self.model))
        self.generate(replies=[OSError("offline"), good, good])
        jobs, _ = judge.schedule(self.output)
        with patch.object(ModelClient, "complete", return_value=response(scores(next(iter(jobs.values()))[0]))):
            judge.run(self.output, self.judge, self.grades, live=True, limit=1)
        self.path.unlink()
        folder = self.path.parent / "analysis"
        command = ["evaluate", "debate-memory-costs", "--run", str(self.output),
                   "--judge", str(self.grades), "--output", str(folder)]
        with patch.object(ModelClient, "complete") as complete:
            main(command)
            with self.assertRaises(SystemExit):
                main(command)
            complete.assert_not_called()
        report = json.loads((folder / "summary.json").read_text())
        self.assertEqual(report["coverage"]["statuses"], dict(generation_failed=1, pending=1, graded=1))
        self.assertEqual(report["judge"]["pending"], 1)
        total = report["generation"]["total"]
        self.assertIsNone(total["tokens"])
        self.assertEqual(total["reported_usage"]["tokens"], 28)
        self.assertEqual(total["request_errors"], 1)
        self.assertIsNone(report["comparisons"]["recall_vs_full"]["all_cost_delta"]["mean_tokens"])
        items = (folder / "pairs.jsonl").read_text()
        self.assertEqual(len(items.splitlines()), 1)
        for secret in ("A fresh answer", "unused-secret", self.cases[0].context.question, "evidence_refs"):
            self.assertNotIn(secret, items + str(report))

    def test_reject_corrupt_mapping_usage_and_invalid_rates(self):
        self.generate()
        judge.run(self.output, self.judge, self.grades)
        path = self.grades / "index.json"
        mapping = json.loads(path.read_text())
        mapping["P01-1-recall.json"]["sample_id"] = mapping["P01-1-full.json"]["sample_id"]
        path.write_text(json.dumps(mapping))
        with self.assertRaisesRegex(ValueError, "mapping"):
            costs.analyze(self.output, judge=self.grades)
        for rates in ([1, -1, 1], [0, 0, float("nan")], [2, 4]):
            with self.assertRaises(ValueError):
                costs.analyze(self.output, rates=rates)
        with self.assertRaisesRegex(ValueError, "--judge"):
            costs.analyze(self.output, judge_rates=[1, 2, 3])
        path = self.output / "P01-1-window.json"
        row = json.loads(path.read_text())
        del row["sha256"]
        row["metrics"].update(cache_hits=6, cache_misses=5)
        path.write_text(json.dumps(dict(row, sha256=_digest(row))))
        with self.assertRaisesRegex(ValueError, "Cache split"):
            costs.analyze(self.output)
