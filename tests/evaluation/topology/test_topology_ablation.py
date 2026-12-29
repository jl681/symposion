import json
from unittest.mock import patch

from symposion.cli import main
from symposion.evaluation.topology import ablation as topology_ablation, costs as topology_costs
from symposion.evaluation.topology.dataset import build_dataset
from symposion.evaluation.topology.quality import analyze
from symposion.models.client import ModelClient

from tests.fixtures.debates import structured_call
from tests.fixtures.responses import response
from tests.fixtures.topology_evaluation import TopologyTestCase


class CommunicationAblationTests(TopologyTestCase):
    def test_controlled_peer_views_single_chair_and_blind_contrasts(self):
        self.build_pilot()
        self.freeze_pilot()
        args = self.args + ["--live", "--communication-ablation"]
        with patch.object(ModelClient, "complete", side_effect=self.ablation_calls()) as complete:
            main(args)
            main(args + ["--resume"])
        self.assertEqual(complete.call_count, 9)
        requests = [c.args[0] for c in complete.call_args_list]
        self.assertEqual(requests[4]["tools"][0]["function"]["name"], "assign_challenges")
        for offset in (0, 1):
            auto, excerpt, full = [requests[i + offset] for i in (2, 5, 7)]
            self.assertEqual(auto["messages"][:-1], full["messages"][:-1])
            self.assertEqual(excerpt["messages"][:-1], full["messages"][:-1])
            self.assertEqual(excerpt["tools"], full["tools"])
            a, e, f = [json.loads(r["messages"][-1]["content"]) for r in (auto, excerpt, full)]
            self.assertNotIn("private chair rationale", str([a, e, f]))
            self.assertEqual(a, {k: v for k, v in f.items() if k != "source_node"})
            peer = f.pop("peer_argument")
            self.assertEqual(e.pop("peer_excerpt"), next(n["text"] for n in peer["nodes"] if n["id"] == "p1"))
            self.assertEqual(e, f)
        dataset, judge = self.quality_fixture(build=False)
        report, _ = analyze(dataset, judge, self.out)
        visibility, selection = (report["contrasts"][k] for k in ("visibility", "selection"))
        self.assertEqual(visibility["same_target"], 2)
        self.assertEqual(visibility["scores"]["engagement"]["mean_difference"], 1)
        self.assertEqual(selection["scores"]["groundedness"]["higher"], 2)
        costs, _ = topology_costs.analyze(self.out, dataset=dataset, judge=judge)
        self.assertEqual(costs["overall"]["all_attempts"]["total"]["llm_calls"], 9)
        self.assertEqual(costs["shared_chair"]["tokens"], 17)
        for name in ("hybrid", "centralized"):
            self.assertEqual(costs["by_topology"][name]["matched"]["standalone_mean_tokens"], 29)
        path = self.out / "T01-1-assignment.json"
        path.write_text(path.read_text().replace("private chair rationale", "tampered"))
        with self.assertRaisesRegex(ValueError, "Shared assignment"):
            topology_costs.analyze(self.out)

    def test_ablation_requires_fixed_inputs_and_recovers_missing_questions(self):
        with self.assertRaises(SystemExit):
            main(self.args + ["--communication-ablation"])
        self.build_pilot()
        self.freeze_pilot()
        calls = self.ablation_calls()
        calls.insert(5, structured_call("No question", self.keys[0], ("p1",), include_question=False))
        calls.insert(0, structured_call("No question", self.keys[0], include_question=False))
        with patch.object(ModelClient, "complete", side_effect=calls) as complete:
            main(self.args + ["--live", "--communication-ablation"])
        self.assertEqual(complete.call_count, 11)
        summary = json.loads((self.out / "summary.json").read_text())
        for name in ("independent", "centralized"):
            self.assertEqual(summary["by_topology"][name]["recovered"], 1)
        self.assertTrue(summary["blocks"][0]["all_completed"])

    def test_ablation_preserves_shared_chair_failure_on_resume(self):
        self.build_pilot()
        self.freeze_pilot()
        calls = self.ablation_calls()[:4] + [response("assign_challenges", reason="bad")]
        args = self.args + ["--live", "--communication-ablation"]
        with patch.object(ModelClient, "complete", side_effect=calls) as complete:
            main(args)
            main(args + ["--resume"])
        self.assertEqual(complete.call_count, 5)
        costs, _ = topology_costs.analyze(self.out)
        self.assertEqual(costs["overall"]["failure_stages"], {"assignment": 2})
        self.assertEqual(costs["shared_chair"]["llm_calls"], 1)
        counts = build_dataset(self.out, self.root, self.out.parent / "dataset")
        self.assertEqual(counts["status"]["not_started"], 4)

    def test_ablation_pairs_each_dimension_only_when_both_scores_exist(self):
        def pair(name, author, ref, score, engagement=None):
            return dict(probe="T01", iteration=1, topology=name, agent_id=author,
                        response={"groundedness": score} if score is not None else {},
                        interaction={"engagement": engagement} if engagement is not None else {},
                        peer_target=ref)

        result = topology_ablation.contrasts([
            pair("hybrid", "epictetus", "a1", 1, 0),
            pair("centralized", "epictetus", "a1", 1, 2),
            pair("decentralized", "epictetus", "a2", 0),
            pair("hybrid", "epicurus", "p1", 0, 1),
            pair("centralized", "epicurus", None, None),
            pair("decentralized", "epicurus", "p1", 2, 1),
        ])
        self.assertEqual(result["visibility"]["planned"], 2)
        self.assertEqual(result["visibility"]["scores"]["engagement"]["mean_difference"], -2)
        self.assertEqual(result["selection"]["same_target"], 1)
        self.assertEqual(result["selection"]["scores"]["engagement"]["n"], 1)
        self.assertEqual(result["selection"]["scores"]["groundedness"]["mean_difference"], -0.5)

    def test_ablation_resume_after_chair_checkpoint_does_not_reassign(self):
        self.build_pilot()
        self.freeze_pilot()
        args = self.args + ["--live", "--communication-ablation"]
        calls = self.ablation_calls()
        with patch.object(ModelClient, "complete", side_effect=calls[:5] + [KeyboardInterrupt()]):
            with self.assertRaises(KeyboardInterrupt):
                main(args)
        self.assertTrue((self.out / "T01-1-assignment.json").exists())
        with patch.object(ModelClient, "complete", side_effect=calls[5:]) as complete:
            main(args + ["--resume"])
        self.assertEqual(complete.call_count, 4)
        costs, _ = topology_costs.analyze(self.out)
        self.assertEqual(costs["shared_chair"]["llm_calls"], 1)
