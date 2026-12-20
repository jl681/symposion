import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from symposion.knowledge.ingestion import BOOKS, MAX_CHARS, ROMAN, build, chapters, chunks, download
from symposion.knowledge.corpus import Corpus, DATA


def fixture(slug):
    book = BOOKS[slug]
    blocks = ["CONTENTS", "CHAPTER I.", "CHAPTER II.", "Preface"]
    for chapter in ROMAN[:book["chapters"]]:
        blocks.append(f"CHAPTER {chapter}.")
        if book["subtitles"]:
            blocks.append("A CHAPTER TITLE.")
        blocks.append("An argument\nabout liberty.")
        sample = DATA / f"{slug}.jsonl"
        if chapter == "II" and sample.exists():
            blocks.extend(json.loads(line)["text"] for line in sample.read_text().splitlines())
        blocks.append("[6] Editorial footnote")
    blocks.extend(["THE END.", "*** END OF THE PROJECT GUTENBERG EBOOK TEST ***", "License"])
    return "\n\n".join(blocks).replace("\n", "\r\n")


class IngestionTests(unittest.TestCase):
    def test_build_and_search(self):
        with tempfile.TemporaryDirectory() as tmp:
            raw = Path(tmp)
            for slug in BOOKS:
                (raw / f"{slug}.txt").write_text(fixture(slug), encoding="utf-8-sig")
            output = raw / "output"
            report = build(raw, output, BOOKS)
            self.assertEqual(sum(len(v["passages"]) for v in report.values()), 14)
            self.assertEqual(json.loads((output / "manifest.json").read_text()), report)
            corpus = Corpus(output)
            self.assertEqual(corpus.search("infallible")[0].id, "mill_on_liberty_ch2_p3")
            self.assertFalse(corpus.search("footnote editorial contents license preface"))
            self.assertEqual(corpus.read("mill_subjection_of_women_ch1_p1").text,
                             "An argument about liberty.")
            with self.assertRaises(FileExistsError):
                build(raw, output, BOOKS)

    def test_reject_incomplete_source(self):
        slug = "on_liberty"
        for marker in ["CHAPTER IV.", "*** END OF THE PROJECT"]:
            with self.assertRaises(ValueError):
                list(chapters(fixture(slug).replace(marker, ""), BOOKS[slug]))

    def test_drift_does_not_publish(self):
        with tempfile.TemporaryDirectory() as tmp:
            raw = Path(tmp)
            slug = "on_liberty"
            (raw / f"{slug}.txt").write_text(fixture(slug).replace("infallible", "altered"))
            with self.assertRaisesRegex(ValueError, "drift"):
                build(raw, raw / "output", [slug])
            self.assertFalse((raw / "output").exists())

    def test_chunk_round_trip(self):
        text = ("A sentence. " * 999).strip()
        parts = list(chunks(text))
        self.assertEqual(" ".join(parts), text)
        self.assertTrue(all(0 < len(p) <= MAX_CHARS for p in parts))

    @patch("symposion.knowledge.ingestion.urlopen")
    def test_download_cache(self, fetch):
        slug = "subjection_of_women"
        fetch.return_value.__enter__.return_value.read.return_value = fixture(slug).encode()
        with tempfile.TemporaryDirectory() as tmp:
            download(Path(tmp), [slug])
            download(Path(tmp), [slug])
            fetch.assert_called_once()
