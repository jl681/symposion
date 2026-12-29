import json
import tempfile
import unittest
from pathlib import Path

from symposion.evaluation.retrieval.annotate import render
from symposion.evaluation.retrieval.bm25 import evaluate
from symposion.evaluation.retrieval.dataset import BASE, read_reviews
from symposion.evaluation.shared.metrics import score
from symposion.knowledge.corpus import Corpus


class EvaluationTests(unittest.TestCase):
    def test_graded_ranking(self):
        m = score(["x", "b", "a"], {"a": 2, "b": 1}, 3)
        self.assertAlmostEqual(m["precision"], 2 / 3)
        self.assertEqual(m["rr"], 0.5)
        self.assertEqual(m["recall"], 1)
        self.assertEqual(m["hit"], 1)
        self.assertAlmostEqual(m["judged_fraction"], 2 / 3)
        self.assertAlmostEqual(m["ndcg"], (0.630929754 + 1.5) / (3 + 0.630929754))

    def test_no_positive_and_short_list(self):
        self.assertIsNone(score([], {"a": 0}, 5)["recall"])
        self.assertEqual(score(["a"], {"a": 1}, 5)["precision"], 0.2)

    def test_review_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "labels.tsv"
            pool = {"q": {"a": 2, "b": 1}}
            path.write_text("q\ta\t0\n")
            self.assertEqual(read_reviews(path, pool), {"q": {"a": 0}})
            path.write_text("q\tunknown\t0\n")
            with self.assertRaises(ValueError):
                read_reviews(path, pool)

    def test_end_to_end_on_fixture(self):
        corpus = Corpus()
        queries = {"q": dict(text="opinion", need="</script>")}
        labels = {"q": {"mill_on_liberty_ch2_p2": 2}}
        page = render(corpus, queries, labels)
        self.assertNotIn("__DATA__", page)
        self.assertIn(r"\u003c/script>", page)
        summary, rows = evaluate(corpus, queries, labels, [1, 5])
        self.assertEqual(summary[1]["mrr"], 1)
        self.assertEqual(len(rows[1]["unjudged"]), 1)

    def test_pilot_size(self):
        queries = [json.loads(line) for line in (BASE / "queries.jsonl").read_text().splitlines()]
        self.assertEqual(len(queries), 10)
        self.assertEqual(len((BASE / "silver.tsv").read_text().splitlines()), 101)
