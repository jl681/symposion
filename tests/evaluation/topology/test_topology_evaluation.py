import json
from contextlib import redirect_stdout
from io import StringIO
from unittest.mock import patch

from symposion.cli import main
from symposion.evaluation.topology import costs as topology_costs
from symposion.evaluation.topology.dataset import build_dataset
from symposion.evaluation.topology.pilot import TOPOLOGIES
from symposion.models.client import ModelClient

from tests.fixtures.responses import response
from tests.fixtures.topology_evaluation import TopologyTestCase


class TopologyEvaluationTests(TopologyTestCase):
    def test_preview_is_free_and_balanced(self):
        with patch.object(ModelClient, "complete") as complete, redirect_stdout(StringIO()) as stream:
            main(self.args + ["--repeat", "3"])
        complete.assert_not_called()
        self.assertFalse(self.out.exists())
        plan = json.loads(stream.getvalue())
        self.assertEqual(plan["trials"], 36)
        self.assertEqual(len({r["transcript"] for r in plan["schedule"]}), 36)
        for i in range(0, 36, 4):
            block = plan["schedule"][i:i+4]
            self.assertEqual({r["topology"] for r in block}, set(TOPOLOGIES))
            self.assertEqual(len({(r["probe"], r["iteration"]) for r in block}), 1)
        for flags in (["--probes", "T01", "T01"], ["--repeat", "0"], ["--probes", "bad"]):
            with self.assertRaises(SystemExit):
                main(self.args + flags)

    def test_all_conditions_and_resume_without_regeneration(self):
        args = self.args + ["--live", "--probes", "T03"]
        calls = [call for name in TOPOLOGIES for call in self.calls(name)]
        with patch.object(ModelClient, "complete", side_effect=calls) as complete:
            main(args)
            main(args + ["--resume"])
            self.assertEqual(complete.call_count, 50)
            with self.assertRaises(SystemExit):
                main(args + ["--resume", "--repeat", "2"])
            with self.assertRaises(SystemExit):
                main(args)
        self.assertNotIn(self.client.key, (self.out / "config.json").read_text())
        summary = json.loads((self.out / "summary.json").read_text())
        self.assertEqual(summary["recorded"], 4)
        self.assertTrue(summary["blocks"][0]["all_completed"])
        for trial in summary["trials"]:
            rows = list(map(json.loads, (self.out / trial["transcript"]).read_text().splitlines()))
            self.assertTrue(all(r["matched_rounds"] for r in rows))
            self.assertEqual([r["round_id"] for r in rows if "result" in r], [1, 1, 2, 2])
            group = summary["by_topology"][trial["topology"]]
            self.assertEqual(group["completed"], 1)
            self.assertEqual(group["first_pass_rate"], 1)
            chaired = trial["topology"] in ("centralized", "hybrid")
            self.assertEqual(group["input_tokens"], 60 if chaired else 48)
            self.assertEqual(group["chair"]["input_tokens"], 12 if chaired else 0)

    def test_failed_assignment_is_counted_after_successful_openings(self):
        calls = self.calls("independent") + self.calls("decentralized")
        calls += self.calls("centralized")[:6] + [response("assign_challenges", reason="missing")]
        calls += self.calls("hybrid")
        with patch.object(ModelClient, "complete", side_effect=calls):
            main(self.args + ["--live", "--probes", "T01"])
        summary = json.loads((self.out / "summary.json").read_text())
        self.assertTrue(summary["blocks"][0]["all_opened"])
        self.assertFalse(summary["blocks"][0]["all_completed"])
        group = summary["by_topology"]["centralized"]
        self.assertEqual(group["completion_after_openings"], 0)
        self.assertEqual(group["failure_stages"], {"assignment": 1})
        self.assertEqual(group["chair"]["llm_calls"], 1)
        counts = build_dataset(self.out, self.root, self.out.parent / "dataset")
        self.assertEqual(counts["status"], {"available": 14, "not_started": 2})
        self.assertEqual(counts["interactions"], 6)

    def test_interrupted_request_keeps_failures_and_unknown_usage(self):
        args = self.args + ["--live", "--probes", "T01"]
        with patch.object(ModelClient, "complete", side_effect=OSError("offline")) as complete:
            with self.assertRaises(SystemExit):
                main(args)
            self.assertEqual(complete.call_count, 2)
        calls = [c for name in TOPOLOGIES[1:] for c in self.calls(name)]
        with patch.object(ModelClient, "complete", side_effect=calls) as complete:
            main(args + ["--resume"])
            self.assertEqual(complete.call_count, 38)
        summary = json.loads((self.out / "summary.json").read_text())
        self.assertEqual(summary["recorded"], 4)
        group = summary["by_topology"]["independent"]
        self.assertEqual(group["completion_rate"], 0)
        self.assertIsNone(group["completion_after_openings"])
        self.assertFalse(summary["blocks"][0]["all_opened"])
        self.assertEqual(group["planned_turns"], 4)
        self.assertEqual(group["attempted_turns"], 2)
        self.assertIsNone(group["first_pass_rate"])
        self.assertIsNone(group["input_tokens"])
        costs, _ = topology_costs.analyze(self.out)
        group = costs["by_topology"]["independent"]
        self.assertIsNone(group["all_attempts"]["total"]["tokens"])
        self.assertIsNone(group["tokens_per_completion"])
        self.assertEqual(group["failed"]["total"]["request_errors"], 2)
        self.assertIsNone(costs["by_topology"]["hybrid"]["matched"]["mean_tokens"])
