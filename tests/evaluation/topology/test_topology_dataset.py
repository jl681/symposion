import json
from unittest.mock import patch

from symposion.cli import main
from symposion.evaluation.shared.judge import configuration
from symposion.evaluation.topology.dataset import build_dataset
from symposion.evaluation.topology.judge import schedule
from symposion.evaluation.topology.pilot import TOPOLOGIES
from symposion.evaluation.topology.quality import analyze
from symposion.knowledge.corpus import Corpus
from symposion.models.client import ModelClient

from tests.fixtures.debates import structured_turn
from tests.fixtures.topology_evaluation import TopologyTestCase


class TopologyDatasetTests(TopologyTestCase):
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
        jobs = schedule(out)
        directory = self.out.parent / "ungraded"
        directory.mkdir()
        (directory / "config.json").write_text(json.dumps(configuration(self.client, jobs)))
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
