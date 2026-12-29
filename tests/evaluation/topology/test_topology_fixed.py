import json
from unittest.mock import patch

from symposion.cli import main
from symposion.evaluation.topology import costs as topology_costs, judge as topology_judge
from symposion.evaluation.topology.dataset import build_dataset
from symposion.evaluation.topology.pilot import TOPOLOGIES
from symposion.evaluation.topology.quality import analyze
from symposion.knowledge.corpus import Corpus
from symposion.models.client import ModelClient

from tests.fixtures.debates import structured_turn
from tests.fixtures.responses import response
from tests.fixtures.topology_evaluation import TopologyTestCase


class FixedOpeningTests(TopologyTestCase):
    def test_fixed_openings_evidence_visibility_cost_and_shared_grades(self):
        self.build_pilot()
        source = json.loads(self.freeze_pilot().read_text())
        pair, = source["blocks"]
        self.assertEqual(pair["source"], "T01-1-independent.jsonl")
        with patch.object(ModelClient, "complete", side_effect=self.fixed_calls()) as complete, \
                patch.object(Corpus, "search", side_effect=AssertionError("No retrieval")):
            main(self.args)
            complete.assert_not_called()
            self.assertFalse(self.out.exists())
            main(self.args + ["--live"])
            main(self.args + ["--live", "--resume"])
        self.assertEqual(complete.call_count, 10)
        requests = [call.args[0] for call in complete.call_args_list]
        turns = [req for req in requests if req["tools"][0]["function"]["name"] == "answer"]
        self.assertEqual(len(turns), 8)
        for i, request in enumerate(turns):
            name = TOPOLOGIES[i // 2]
            agent = ("epictetus", "epicurus")[i % 2]
            self.assertEqual(len(request["tools"]), 1)
            system, _, own, current = request["messages"]
            self.assertNotIn("English keywords", system["content"])
            self.assertEqual(json.loads(own["content"]), pair["answers"][agent])
            state = json.loads(current["content"])
            self.assertEqual(state["steps_left"], 1)
            self.assertEqual(state["searches"], [])
            self.assertEqual(state["observations"], [
                dict(passage_id=p["id"], text=p["text"]) for p in pair["evidence"][agent]])
            self.assertEqual(state["citable_passage_ids"], [self.keys[i % 2]])
            self.assertEqual("inbox" in state, name in ("decentralized", "hybrid"))
            self.assertEqual("chair_assignment" in state, name in ("centralized", "hybrid"))
        dataset, judge = self.quality_fixture(build=False)
        self.assertEqual(len(topology_judge.schedule(dataset)), 18)
        report, pairs = analyze(dataset, judge, self.out)
        self.assertEqual(report["paired"], 8)
        self.assertEqual(len({p["opening_sample_id"] for p in pairs}), 2)
        costs, _ = topology_costs.analyze(self.out, dataset=dataset, judge=judge)
        self.assertEqual(costs["fixed_inputs"]["source_openings_excluded"]["llm_calls"], 6)
        self.assertEqual(costs["overall"]["all_attempts"]["total"]["llm_calls"], 10)
        self.assertEqual(costs["overall"]["all_attempts"]["stages"]["opening"]["tokens"], 0)

    def test_freeze_skips_only_failed_pairs_and_preserves_failure_audit(self):
        self.build_pilot()
        first = self.out / "T01-1-independent.jsonl"
        rows = list(map(json.loads, first.read_text().splitlines()))
        rows[1]["result"].update(answer=None, error="missing evidence")
        first.write_text("".join(json.dumps(r) + "\n" for r in rows[:2]))
        second = self.out / "T01-1-decentralized.jsonl"
        # No second-round data or grades should be needed to select an opening.
        second.write_text("\n".join(second.read_text().splitlines()[:2]) + "\n")
        data = json.loads(self.freeze_pilot().read_text())
        self.assertEqual(data["blocks"][0]["source"], second.name)
        self.assertEqual(data["opening_failures"], [
            dict(transcript=first.name, errors={"epicurus": "missing evidence"})])

    def test_missing_pair_never_falls_back_to_live_retrieval(self):
        self.build_pilot()
        for path in self.out.glob("*.jsonl"):
            rows = list(map(json.loads, path.read_text().splitlines()))
            rows[0]["result"].update(answer=None, error="failed")
            path.write_text("".join(json.dumps(r) + "\n" for r in rows[:2]))
        data = json.loads(self.freeze_pilot().read_text())
        self.assertEqual(len(data["opening_failures"]), 4)
        self.assertIsNone(data["blocks"][0]["source"])
        with patch.object(ModelClient, "complete") as complete, self.assertRaises(SystemExit):
            main(self.args + ["--live"])
        complete.assert_not_called()
        self.assertFalse(self.out.exists())

    def test_fixed_inputs_reject_drift_before_requests_and_during_resume(self):
        self.build_pilot()
        path = self.freeze_pilot()
        original = path.read_bytes()
        with patch.object(ModelClient, "complete") as complete:
            for flags in (["--repeat", "2"], ["--probes", "T02"]):
                with self.assertRaises(SystemExit):
                    main(self.args + ["--live", *flags])
            data = json.loads(original)
            data["blocks"][0]["evidence"]["epictetus"][0]["text"] = "changed"
            path.write_text(json.dumps(data))
            with self.assertRaises(SystemExit):
                main(self.args + ["--live"])
            complete.assert_not_called()
        path.write_bytes(original)
        with patch.object(ModelClient, "complete", side_effect=self.fixed_calls()):
            main(self.args + ["--live"])
        trace = self.out / "T01-1-independent.jsonl"
        rows = list(map(json.loads, trace.read_text().splitlines()))
        rows[-1]["result"]["metrics"]["fixed_passage_ids"] = [self.keys[0]]
        trace.write_text("".join(json.dumps(r) + "\n" for r in rows))
        with patch.object(ModelClient, "complete") as complete, self.assertRaises(SystemExit):
            main(self.args + ["--live", "--resume"])
        complete.assert_not_called()
        with self.assertRaisesRegex(ValueError, "second-round evidence"):
            build_dataset(self.out, self.root, self.out.parent / "samples")
        with self.assertRaisesRegex(ValueError, "second-round evidence"):
            topology_costs.analyze(self.out)

    def test_fixed_answers_retain_evidence_on_correction_and_reject_search(self):
        self.build_pilot()
        self.freeze_pilot()
        calls = self.fixed_calls()
        calls.insert(0, structured_turn(self.keys[1], "Foreign citation")[-1])
        calls[2] = response("search", query="pain")
        with patch.object(ModelClient, "complete", side_effect=calls) as complete, \
                patch.object(Corpus, "search", side_effect=AssertionError("No retrieval")):
            main(self.args + ["--live"])
        first, repair = [c.args[0] for c in complete.call_args_list[:2]]
        self.assertEqual(first["messages"][1:], repair["messages"][1:])
        self.assertEqual([t["function"]["name"] for t in repair["tools"]], ["answer"])
        rows = list(map(json.loads, (self.out / "T01-1-independent.jsonl").read_text().splitlines()))
        self.assertTrue(rows[2]["result"]["metrics"]["recovered"])
        self.assertIsNotNone(rows[3]["result"]["error"])
        self.assertEqual(rows[3]["result"]["metrics"]["actions"], [])

    def test_repeated_fixed_blocks_keep_distinct_openings_and_chair_failures(self):
        calls = []
        for i in range(2):
            for name in TOPOLOGIES[i:] + TOPOLOGIES[:i]:
                block = self.calls(name)
                block[2] = structured_turn(self.keys[0], f"Opening {i} by {name}")[-1]
                calls.extend(block)
        with patch.object(ModelClient, "complete", side_effect=calls):
            main(self.args + ["--live", "--probes", "T01", "--repeat", "2"])
        self.freeze_pilot()
        second = self.fixed_calls()[2:] + self.fixed_calls()[:2]
        second[2:5] = [response("assign_challenges", reason="invalid")]
        with patch.object(ModelClient, "complete", side_effect=self.fixed_calls() + second):
            main(self.args + ["--live"])
        for iteration, source in enumerate(("independent", "decentralized"), start=1):
            for name in TOPOLOGIES:
                line = (self.out / f"T01-{iteration}-{name}.jsonl").read_text().splitlines()[0]
                graph = json.loads(line)["result"]["answer"]["argument"]
                self.assertEqual(graph["nodes"][0]["text"], f"Opening {iteration-1} by {source}")
        counts = build_dataset(self.out, self.root, self.out.parent / "samples")
        self.assertEqual(counts["contributions"], 18)
        self.assertEqual(counts["status"]["not_started"], 2)
        report, _ = topology_costs.analyze(self.out)
        self.assertEqual(report["overall"]["failure_stages"], {"assignment": 1})
