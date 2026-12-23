import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from symposion.cli import main
from symposion.evaluation import topology_ablation, topology_budget, topology_costs, topology_judge
from symposion.evaluation.topology_quality import analyze
from symposion.evaluation.topology import TOPOLOGIES
from symposion.evaluation.topology_dataset import build_dataset
from symposion.knowledge.corpus import Corpus
from symposion.models.client import ModelClient
from symposion.paths import PACKAGE
from tests.test_llm_policy import response
from tests.test_structured_exchange import structured_call, structured_turn


class TopologyEvaluationTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.out = Path(folder.name) / "run"
        self.root = PACKAGE / "data"
        self.args = ["evaluate", "topology", "--directory", str(self.root), "--output", str(self.out)]
        for stream in (redirect_stdout(StringIO()), redirect_stderr(StringIO())):
            stream.__enter__()
            self.addCleanup(stream.__exit__, None, None, None)
        self.keys = [Corpus(self.root / name).search("pain")[0].id for name in ("epictetus", "epicurus")]
        self.client = ModelClient("deepseek", "fixture", "never-persist-this")
        configure = patch.object(ModelClient, "configure", return_value=self.client)
        configure.start()
        self.addCleanup(configure.stop)

    def calls(self, topology):
        a, b = self.keys
        calls = structured_turn(a, "A opening") + structured_turn(b, "B opening")
        if topology in ("centralized", "hybrid"):
            choice = response("assign_challenges", reason="scope",
                              epictetus=dict(node="p1", challenge="scope"),
                              epicurus=dict(node="p1", challenge="evidence"))
            choice["usage"] = dict(prompt_tokens=12, completion_tokens=5)
            calls.append(choice)
        refs = ("p1",) if topology in ("decentralized", "hybrid") else ()
        return calls + structured_turn(a, "A response", refs) + structured_turn(b, "B response", refs)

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

    def build_pilot(self):
        calls = [call for name in TOPOLOGIES for call in self.calls(name)]
        with patch.object(ModelClient, "complete", side_effect=calls):
            main(self.args + ["--live", "--probes", "T01"])

    def test_blind_dataset_visibility_pairing_and_reproducibility(self):
        self.build_pilot()
        out = self.out.parent / "dataset"
        with patch.object(ModelClient, "configure", side_effect=AssertionError("Offline only")):
            main(["evaluate", "topology-dataset", "--run", str(self.out),
                  "--directory", str(self.root), "--output", str(out)])
        second = self.out.parent / "rebuilt"
        counts = build_dataset(self.out, self.root, second)
        self.assertEqual(counts["contributions"], 16)
        self.assertEqual(counts["interactions"], 8)
        for file in out.iterdir():
            self.assertEqual(file.read_bytes(), (second / file.name).read_bytes())
        with self.assertRaisesRegex(ValueError, "new output"):
            build_dataset(self.out, self.root, out)

        def read(name):
            return list(map(json.loads, (out / name).read_text().splitlines()))

        contributions = {r["sample_id"]: r for r in read("contributions.jsonl")}
        interactions = {r["sample_id"]: r for r in read("interactions.jsonl")}
        self.assertEqual(len(contributions), 16)
        base = {"sample_id", "question", "argument", "evidence"}
        extra = {"independent": set(), "decentralized": {"peer_argument", "target_refs"},
                 "centralized": {"challenge", "source_node", "peer_excerpt"},
                 "hybrid": {"challenge", "source_node", "peer_argument", "target_refs"}}
        for record in read("index.jsonl"):
            key = record["sample_id"]
            sample = contributions[key]
            self.assertEqual(set(sample), base)
            agent = record["agent_id"]
            corpus = Corpus(self.root / agent)
            entry, = sample["evidence"]
            self.assertEqual(entry["text"], corpus.read(entry["id"]).text)
            if record["round_id"] == 1:
                self.assertNotIn(key, interactions)
                continue
            data = interactions[key]
            self.assertEqual(set(data), base | {"own_opening"} | extra[record["topology"]])
            self.assertEqual(data["own_opening"], contributions[record["opening_sample_id"]]["argument"])
            self.assertEqual(data["own_opening"]["nodes"][0]["text"],
                             "A opening" if agent == "epictetus" else "B opening")
            if "peer_argument" in data:
                self.assertEqual(data["peer_argument"]["nodes"][0]["text"],
                                 "B opening" if agent == "epictetus" else "A opening")
                self.assertEqual(data["target_refs"], ["p1"])

    def test_dataset_counts_failed_opening_and_blocked_turns(self):
        calls = [OSError("offline")] + structured_turn(self.keys[1], "Only one opening")
        with patch.object(ModelClient, "complete", side_effect=calls), self.assertRaises(SystemExit):
            main(self.args + ["--live", "--probes", "T01"])
        out = self.out.parent / "dataset"
        with self.assertRaises(FileNotFoundError):
            build_dataset(self.out, self.root, out)
        self.assertFalse(out.exists())
        calls = [call for name in TOPOLOGIES[1:] for call in self.calls(name)]
        with patch.object(ModelClient, "complete", side_effect=calls):
            main(self.args + ["--live", "--probes", "T01", "--resume"])
        counts = build_dataset(self.out, self.root, out)
        self.assertEqual(counts["status"], {"available": 13, "failed": 1, "not_started": 2})
        self.assertEqual(counts["interactions"], 6)
        jobs = topology_judge.schedule(out)
        directory = self.out.parent / "ungraded"
        directory.mkdir()
        (directory / "config.json").write_text(json.dumps(topology_judge.configuration(self.client, jobs)))
        (directory / "results.json").write_text("[]")
        report, _ = analyze(out, directory, self.out)
        self.assertEqual(report["all_pairs"]["independent"]["missing"],
                         {"opening_failed": 1, "response_not_started": 1})

    def test_invalid_sources_cannot_publish_a_partial_dataset(self):
        self.build_pilot()
        out = self.out.parent / "dataset"
        with self.assertRaisesRegex(ValueError, "Corpus differs"):
            build_dataset(self.out, self.out, out)
        path = self.out / "T01-1-hybrid.jsonl"
        original = path.read_text()
        for key in ("excerpt", "target_refs", "citations", "inbox_ids", "truncated"):
            with self.subTest(key=key):
                rows = list(map(json.loads, original.splitlines()))
                if key == "excerpt":
                    rows[2]["chair"]["assignments"][0][key] = "forged"
                elif key == "inbox_ids":
                    rows[-1][key] = []
                elif key == "truncated":
                    rows.pop()
                else:
                    rows[-1]["result"]["answer"][key] = ["t1"]
                path.write_text("".join(json.dumps(row) + "\n" for row in rows))
                with self.assertRaisesRegex(ValueError, "T01-1-hybrid"):
                    build_dataset(self.out, self.root, out)
                self.assertFalse(out.exists())

    def freeze_pilot(self):
        fixed = self.out.parent / "fixed"
        with patch.object(ModelClient, "complete", side_effect=AssertionError("Offline only")):
            main(["evaluate", "topology-freeze", "--run", str(self.out),
                  "--directory", str(self.root), "--output", str(fixed)])
        self.out = self.out.parent / "replay"
        self.args = ["evaluate", "topology", "--directory", str(self.root), "--output", str(self.out),
                     "--fixed-inputs", str(fixed)]
        return fixed / "manifest.json"

    def fixed_calls(self):
        calls = []
        for name in TOPOLOGIES:
            original = self.calls(name)
            if name in ("centralized", "hybrid"):
                calls.append(original[6])
            calls.extend([original[-4], original[-1]])
        return calls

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

    def ablation_calls(self):
        calls = self.fixed_calls()
        calls[4] = response("assign_challenges", reason="private chair rationale",
                            epictetus=dict(node="p1", challenge="scope"),
                            epicurus=dict(node="p1", challenge="scope"))
        calls[4]["usage"] = dict(prompt_tokens=12, completion_tokens=5)
        return calls[:5] + calls[8:] + calls[8:]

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

    def quality_fixture(self, *, build=True):
        if build:
            self.build_pilot()
        dataset, judge = self.out.parent / "dataset", self.out.parent / "judge"
        build_dataset(self.out, self.root, dataset)
        jobs = topology_judge.schedule(dataset)
        index = [json.loads(line) for line in (dataset / "index.jsonl").read_text().splitlines()]
        metadata = {r["sample_id"]: r for r in index}
        attempts = []
        for (view, sid), (rule, _) in jobs.items():
            r = metadata[sid]
            score = 1
            if r["round_id"] == 2 and r["topology"] == "independent":
                score = 0
            elif r["round_id"] == 2 and r["topology"] == "hybrid":
                score = 2
            data = {key: dict(score=score, reason="Fixture", evidence_refs=[min(v) for v in c.groups.values()])
                    for key, c in rule.criteria.items()}
            metrics = dict(model=self.client.model, agent_id="judge", stage=view, llm_calls=1,
                           request_errors=0, input_tokens=10, output_tokens=3, llm_ms=5,
                           cache_hits=4, cache_misses=6)
            attempts.append(dict(rule.validate(data), metrics=metrics))
        error = dict(attempts[0], error_type="validation", error="Rejected")
        error.pop("grades")
        judge.mkdir()
        (judge / "config.json").write_text(json.dumps(topology_judge.configuration(self.client, jobs)))
        (judge / "results.json").write_text(json.dumps([error, *attempts]))
        return dataset, judge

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
