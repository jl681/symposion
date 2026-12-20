"""Expand the bundled samples into Chapter II source blocks in a new directory."""

import json
import re
from dataclasses import asdict, replace
from pathlib import Path
from urllib.request import urlopen

from symposion.knowledge.corpus import DATA, Passage


def chapter_blocks(text: str) -> list[str]:
    blocks = [" ".join(b.split()) for b in re.split(r"\n[ \t]*\n+", text.replace("\r", ""))]
    start = blocks.index("CHAPTER II.")
    end = blocks.index("CHAPTER III.", start + 1)
    return blocks[start + 2:end]  # Skip the chapter number and title.


def expand(path: Path, text: str) -> str:
    samples = [Passage(**json.loads(line)) for line in path.read_text().splitlines()]
    passages = {}
    for number, block in enumerate(chapter_blocks(text), 1):
        passage = replace(samples[0], id=f"mill_{path.stem}_ch2_p{number}",
                          paragraph=number, text=block)
        passages[passage.id] = passage
    for sample in samples:
        if passages.get(sample.id) != sample:
            raise ValueError(f"Source changed near {sample.id}. Check paragraph boundaries.")
    return "".join(json.dumps(asdict(p), ensure_ascii=False) + "\n" for p in passages.values())


def configure(parser):
    parser.add_argument("destination", type=Path)


def main(args):
    files = {}
    for path in sorted(DATA.glob("*.jsonl")):
        url = json.loads(path.read_text().splitlines()[0])["source_url"]
        with urlopen(url, timeout=30) as response:
            files[path.name] = expand(path, response.read().decode("utf-8-sig"))
    args.destination.mkdir(parents=True, exist_ok=False)
    for name, content in files.items():
        (args.destination / name).write_text(content, encoding="utf-8")
