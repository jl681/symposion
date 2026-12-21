import io
import json
import unittest
from contextlib import redirect_stdout
from dataclasses import asdict, replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from symposion.cli import main
from symposion.evaluation.memory_dataset import load_pilot
from symposion.evaluation.memory_retrieval import evaluate, load_extracted


def tied(question, quotes):
    return [[1.0]] * (len(quotes) + 1)


class MemoryRetrievalTests(unittest.TestCase):
    def setUp(self):
        self.pilot = load_pilot()
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "per_turn.jsonl"
        self.records = [dict(turn_id=m.turn_id, reference=asdict(m), accepted=[asdict(m)])
                        for m in self.pilot.memories]

    def save(self):
        self.path.write_text("".join(json.dumps(r) + "\n" for r in self.records))

    def test_partial_revision_and_no_target_controls(self):
        scores, rows = evaluate(self.pilot, {"reference": self.pilot.memories[:-1]}, tied, 2)
        self.assertEqual(scores["reference"]["scored"], 8)
        self.assertEqual(scores["reference"]["complete"], 1)
        self.assertEqual(rows[2]["metrics"], dict(precision=.5, recall=.5, rr=1))
        self.assertEqual(rows[2]["missed"], [8])
        self.assertEqual(rows[0]["metrics"]["rr"], .5)
        for row in rows[-2:]:
            self.assertIsNone(row["metrics"])
            self.assertEqual(len(row["hits"]), 2)

    def test_duplicate_excerpt_and_truncation(self):
        first, eighth = self.pilot.memories[0], self.pilot.memories[7]
        pool = [first, first, replace(eighth, quote=eighth.quote[:-1])]
        _, rows = evaluate(self.pilot, {"extracted": pool}, tied, 3)
        self.assertEqual(rows[2]["metrics"]["precision"], 1 / 3)
        self.assertEqual(rows[2]["metrics"]["recall"], .5)
        self.assertEqual(rows[1]["metrics"]["rr"], 0)

    def test_missing_candidate_vs_missing_turn(self):
        self.records[0]["accepted"] = []
        self.save()
        items = load_extracted(self.path, self.pilot)
        self.assertEqual(len(items), 8)
        self.records.pop()
        self.save()
        with self.assertRaisesRegex(ValueError, "Incomplete"):
            load_extracted(self.path, self.pilot)

    @patch("symposion.evaluation.memory_retrieval.MultilingualE5")
    def test_comparison_cli(self, model):
        self.records[2]["accepted"][0]["kind"] = "open_question"
        self.save()
        args = ["evaluate", "memory-retrieval", "--extracted", str(self.path)]
        out = self.path.parent / "reports"
        with redirect_stdout(io.StringIO()):
            main(args + ["--check-only"])
            model.assert_not_called()
            model.return_value.cache_key = "fake"
            model.return_value.side_effect = tied
            main(args + ["--output", str(out), "--top-k", "9"])
        summary = json.loads((out / "summary.json").read_text())
        self.assertTrue(summary["same_ranker_inputs"])
        self.assertEqual(summary["scores"]["reference"], summary["scores"]["extracted"])
        self.assertEqual(summary["scores"]["reference"]["complete"], 8)
        rows = [json.loads(line) for line in (out / "per_probe.jsonl").read_text().splitlines()]
        self.assertEqual(len(rows), 20)
        self.assertTrue(all(len(row["hits"]) == 8 for row in rows))
        self.assertEqual(model.return_value.call_count, 10)
