"""Build separate Epictetus and Epicurus corpora from numbered MIT archive texts."""

import hashlib
import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from urllib.request import urlopen

from symposion.knowledge.corpus import Passage
from symposion.paths import PACKAGE, ROOT


@dataclass(frozen=True)
class Edition:
    author: str
    title: str
    translator: str
    slug: str

    @property
    def url(self):
        return f"https://classics.mit.edu/{self.author}/{self.slug}"

    @property
    def key(self):
        return self.author.lower()

    def passage(self, section, text, *, excerpt=False):
        key = f"{self.key}_{self.slug}_s{section}"
        return Passage(key + ("_excerpt" if excerpt else ""), self.author, self.title,
                       f"Section {section}", 1, text, self.url + ".html")


EDITIONS = (
    Edition("Epictetus", "The Enchiridion", "Elizabeth Carter", "epicench"),
    Edition("Epicurus", "Principal Doctrines", "Robert Drew Hicks", "princdoc"),
)


def sections(edition, raw):
    text = raw.decode("utf-8-sig").replace("\r", "")
    headings = [edition.title, f"By {edition.author}", f"Translated by {edition.translator}"]
    header, *parts = re.split(r"(?m)^[ \t]*(\d+)\.[ \t]*", text, maxsplit=21)
    if not set(headings).issubset(line.strip() for line in header.splitlines()):
        raise ValueError(f"Unexpected edition for {edition.title}")
    if parts[::2] != [str(n) for n in range(1, 22)]:
        raise ValueError(f"Expected consecutive sections 1 through 21 in {edition.title}")
    result = []
    for number, block in enumerate(parts[1:-2:2], 1):
        body = " ".join(block.split())
        if not body:
            raise ValueError(f"Empty section {number}")
        result.append(edition.passage(number, body))
    samples = PACKAGE / "data" / edition.key / "excerpts.jsonl"
    by_id = {p.id + "_excerpt": p for p in result}
    for line in samples.read_text(encoding="utf-8").splitlines():
        sample = Passage(**json.loads(line))
        if sample.id not in by_id or sample.text not in by_id[sample.id].text:
            raise ValueError(f"Excerpt mismatch in {sample.id}")
    return result


def build(edition, raw, passages, output):
    manifest = dict(edition=asdict(edition), source_url=edition.url + ".1b.txt",
                    sha256=hashlib.sha256(raw).hexdigest(), sections=len(passages))
    target = output / edition.key
    target.mkdir(parents=True, exist_ok=False)
    (target / "passages.jsonl").write_text(
        "".join(json.dumps(asdict(p), ensure_ascii=False) + "\n" for p in passages), encoding="utf-8")
    (target / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")


def configure(parser):
    parser.add_argument("--raw", type=Path, default=ROOT / "data/raw/classics")
    parser.add_argument("--output", type=Path, default=ROOT / "data/processed/classics")
    parser.add_argument("--download", action="store_true", help="Fetch missing source files")
    parser.set_defaults(parser=parser)


def main(args):
    try:
        for edition in EDITIONS:
            if (args.output / edition.key).exists():
                raise ValueError("Destination exists. Choose a fresh --output directory.")
        sources = []
        for edition in EDITIONS:
            path = args.raw / (edition.slug + ".1b.txt")
            if args.download and not path.exists():
                with urlopen(edition.url + ".1b.txt", timeout=30) as response:
                    raw = response.read()
                passages = sections(edition, raw)
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(raw)
            else:
                raw = path.read_bytes()
                passages = sections(edition, raw)
            sources.append((edition, raw, passages))
        for edition, raw, passages in sources:
            build(edition, raw, passages, args.output)
            print(f"{edition.author} | 20 sections | {args.output / edition.key}")
    except (OSError, ValueError) as exc:
        args.parser.error(str(exc))
