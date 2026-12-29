import math
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from symposion.knowledge.import_mill import expand
from symposion.knowledge.corpus import Corpus, DATA
from symposion.knowledge.retrieval import BM25


class RetrievalTests(unittest.TestCase):
    def setUp(self):
        self.corpus = Corpus()
        self.p = self.corpus.read("mill_utilitarianism_ch2_p2")

    def test_search_then_read(self):
        hit, = self.corpus.search("HAPPINESS, pleasure!")
        self.assertEqual(hit.id, self.p.id)
        self.assertLess(len(hit.snippet), len(self.p.text))
        self.assertIn("Greatest Happiness Principle", self.corpus.read(hit.id).text)
        self.assertEqual(self.corpus.search("infallible")[0].id, "mill_on_liberty_ch2_p3")

    def test_no_match_and_limits(self):
        for query in ("", "zzznonexistent", "幸福"):
            self.assertEqual(self.corpus.search(query), [])
        with self.assertRaises(KeyError):
            self.corpus.read("missing")
        with self.assertRaises(ValueError):
            self.corpus.search("utility", 0)
        self.assertEqual(len(self.corpus.search("opinion", 1)), 1)

    def test_score_and_stable_ties(self):
        index = BM25({key: replace(self.p, id=key, text=text) for key, text in
                      [("b", "joy joy"), ("a", "joy joy"), ("c", "joy sad")]})
        hits = index.search("joy joy")
        self.assertEqual([h.id for h in hits], ["a", "b", "c"])
        self.assertAlmostEqual(hits[0].score, math.log1p(0.5 / 3.5) * 4.4 / 3.2)
        self.assertGreater(hits[0].score, hits[2].score)

    def test_duplicate_id(self):
        with tempfile.TemporaryDirectory() as tmp:
            line = (DATA / "utilitarianism.jsonl").read_text()
            (Path(tmp) / "bad.jsonl").write_text(line * 2)
            with self.assertRaisesRegex(ValueError, "Duplicate ID"):
                Corpus(Path(tmp))

    def test_import_checks_sample_alignment(self):
        source = f"CHAPTER II.\n\nTitle\n\nFirst\nblock.\n\n{self.p.text}\n\nCHAPTER III."
        path = DATA / "utilitarianism.jsonl"
        self.assertEqual(len(expand(path, source).splitlines()), 2)
        with self.assertRaisesRegex(ValueError, "Source changed"):
            expand(path, source.replace("First", "Extra\n\nFirst"))
