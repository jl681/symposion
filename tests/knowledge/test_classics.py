import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock

from symposion.agent.philosopher import PhilosopherAgent
from symposion.domain.profile import EPICTETUS_PROFILE, EPICURUS_PROFILE
from symposion.cli import main
from symposion.knowledge.corpus import Corpus
from symposion.knowledge.import_classics import EDITIONS, sections
from symposion.paths import PACKAGE


def fixture(edition):
    samples = PACKAGE / "data" / edition.key / "excerpts.jsonl"
    blocks = {n: "Fixture passage." for n in range(1, 22)}
    for line in samples.read_text().splitlines():
        row = json.loads(line)
        blocks[int(row["chapter"].split()[-1])] = row["text"].replace(" ", "\n", 1)
    header = f"{edition.title}\nBy {edition.author}\nTranslated by {edition.translator}\n"
    return (header + "".join(f"{n}. {text}\n" for n, text in blocks.items())).encode()


class ClassicsTests(unittest.TestCase):
    def test_bundled_evidence(self):
        for profile, query, section in [(EPICTETUS_PROFILE, "fortitude", 10),
                                        (EPICURUS_PROFILE, "pleasure", 3)]:
            corpus = Corpus(PACKAGE / "data" / profile.agent_id)
            agent = PhilosopherAgent(profile, corpus, Mock())
            hit, = agent.corpus.search(query)
            self.assertEqual(corpus.read(hit.id).chapter, f"Section {section}")
            self.assertTrue(hit.id.endswith("_excerpt"))

    def test_import_both_and_protect_previous_run(self):
        with TemporaryDirectory() as folder, redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            root = Path(folder)
            for edition in EDITIONS:
                (root / (edition.slug + ".1b.txt")).write_bytes(fixture(edition))
            args = ["import-classics", "--raw", folder, "--output", folder]
            main(args)
            for edition in EDITIONS:
                path = root / edition.key
                corpus = Corpus(path)
                self.assertEqual(corpus.authors, {edition.author})
                self.assertEqual(corpus.read(edition.passage(20, "").id).chapter, "Section 20")
                self.assertEqual(json.loads((path / "manifest.json").read_text())["sections"], 20)
                with self.assertRaises(KeyError):
                    corpus.read(edition.passage(21, "").id)
            with self.assertRaises(SystemExit):
                main(args)

    def test_reject_changed_sources(self):
        for edition in EDITIONS:
            raw = fixture(edition)
            for token in (b"Translated by", b"21.", b"15.", b"pain"):
                with self.assertRaises(ValueError):
                    sections(edition, raw.replace(token, b"changed"))
