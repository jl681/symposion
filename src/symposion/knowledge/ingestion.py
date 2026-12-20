"""Build a versioned Mill corpus from Gutenberg UTF-8 text files."""

import hashlib
import json
import re
from dataclasses import asdict
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlopen

from symposion.paths import ROOT
from symposion.knowledge.corpus import Corpus, DATA, Passage

BOOKS = json.loads((DATA.parent / "manifest.json").read_text(encoding="utf-8"))
ROMAN = ("I", "II", "III", "IV", "V")
MAX_CHARS = 4000


def source(book):
    number = book["gutenberg"]
    return f"https://www.gutenberg.org/cache/epub/{number}/pg{number}.txt"


def chapters(text, book):
    """Anchor at the last chapter I to skip On Liberty's table of contents."""
    text = text.replace("\r", "")
    end = re.search(r"(?im)^\*{3}\s*END OF (?:THE|THIS) PROJECT GUTENBERG", text)
    if not end:
        raise ValueError("Missing Gutenberg end marker")
    body = text[:end.start()]
    headers = list(re.finditer(r"(?m)^[ \t]*CHAPTER ([IVX]+)\.[ \t]*$", body))
    first = [i for i, match in enumerate(headers) if match[1] == "I"]
    if not first:
        raise ValueError("Missing chapter I")
    headers = headers[first[-1]:]
    if tuple(h[1] for h in headers) != ROMAN[:book["chapters"]]:
        raise ValueError("Missing or out-of-order chapters")
    for i, header in enumerate(headers):
        stop = headers[i + 1].start() if i + 1 < len(headers) else len(body)
        section = body[header.end():stop]
        section = re.split(r"(?im)^[ \t]*(?:THE END\.|FOOTNOTES?:?|\[(?:\d+|[A-Z])\][ \t]+.*)[ \t]*$",
                           section, maxsplit=1)[0]
        blocks = [" ".join(x.split()) for x in re.split(r"\n[ \t]*\n+", section.strip()) if x.strip()]
        if book["subtitles"]:
            if not blocks or not blocks[0].isupper():
                raise ValueError(f"Unexpected subtitle in chapter {header[1]}")
            blocks.pop(0)
        if not blocks:
            raise ValueError(f"Empty chapter {header[1]}")
        yield header[1], blocks


def chunks(text):
    """Prefer sentence boundaries, then spaces, without dropping characters."""
    while len(text) > MAX_CHARS:
        cut = text.rfind(". ", 0, MAX_CHARS) + 1
        if cut < MAX_CHARS // 2:
            cut = text.rfind(" ", 0, MAX_CHARS)
        if cut <= 0:
            raise ValueError("Unbroken token exceeds chunk limit")
        yield text[:cut]
        text = text[cut:].lstrip()
    yield text


def passages(slug, text):
    book = BOOKS[slug]
    for chapter, blocks in chapters(text, book):
        for number, block in enumerate(blocks, 1):
            key = f"mill_{slug}_ch{ROMAN.index(chapter) + 1}_p{number}"
            parts = list(chunks(block))
            for index, part in enumerate(parts, 1):
                suffix = f"_s{index}" if len(parts) > 1 else ""
                yield Passage(key + suffix, "John Stuart Mill", book["title"],
                              chapter, number, part, source(book))


def build(raw, output, books):
    if output.exists():
        raise FileExistsError(f"Choose a new destination: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    report = {}
    with TemporaryDirectory(dir=output.parent) as tmp:
        stage = Path(tmp) / "corpus"
        stage.mkdir()
        for slug in books:
            data = (raw / f"{slug}.txt").read_bytes()
            rows = list(passages(slug, data.decode("utf-8-sig")))
            counts = {}
            with (stage / f"{slug}.jsonl").open("w", encoding="utf-8") as file:
                for row in rows:
                    counts[row.chapter] = counts.get(row.chapter, 0) + 1
                    print(json.dumps(asdict(row), ensure_ascii=False), file=file)
            report[slug] = dict(source=source(BOOKS[slug]),
                                sha256=hashlib.sha256(data).hexdigest(), passages=counts)
        corpus = Corpus(stage)
        for slug in books:
            sample = DATA / f"{slug}.jsonl"
            if sample.exists():
                for line in sample.read_text(encoding="utf-8").splitlines():
                    expected = Passage(**json.loads(line))
                    if corpus.read(expected.id) != expected:
                        raise ValueError(f"Source drift at {expected.id}")
        (stage / "manifest.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        stage.rename(output)
    return report


def download(raw, books):
    raw.mkdir(parents=True, exist_ok=True)
    for slug in books:
        path = raw / f"{slug}.txt"
        if path.exists():
            continue
        with urlopen(source(BOOKS[slug]), timeout=30) as response:
            data = response.read()
        list(chapters(data.decode("utf-8-sig"), BOOKS[slug]))
        with path.open("xb") as file:
            file.write(data)


def configure(parser):
    parser.add_argument("--raw", type=Path, default=ROOT / "data/raw/mill")
    parser.add_argument("--output", type=Path, default=ROOT / "data/processed/mill")
    parser.add_argument("--book", choices=BOOKS, action="append")
    parser.add_argument("--download", action="store_true", help="Fetch missing files only")


def main(args):
    parser = args.parser
    selected = args.book or list(BOOKS)
    try:
        if args.download:
            download(args.raw, selected)
        print(json.dumps(build(args.raw, args.output, selected), indent=2))
    except (OSError, ValueError, KeyError) as exc:
        parser.exit(1, f"Import failed: {exc}\n")
