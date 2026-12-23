"""Passage storage and exact lookup for a passage corpus."""

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

from symposion.knowledge.retrieval import BM25, SearchResult

from symposion.paths import DATA


@dataclass(frozen=True)
class Passage:
    id: str
    author: str
    title: str
    chapter: str
    paragraph: int
    text: str
    source_url: str


class Corpus:
    def __init__(self, directory: Path = DATA):
        self.directory = directory.resolve()
        self._passages = {}
        for path in sorted(directory.glob("*.jsonl")):
            for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                try:
                    passage = Passage(**json.loads(line))
                    if type(passage.paragraph) is not int or passage.paragraph < 1:
                        raise ValueError("Invalid paragraph number")
                    for field, value in vars(passage).items():
                        if field != "paragraph" and not (isinstance(value, str) and value.strip()):
                            raise ValueError(f"Invalid {field}")
                    if passage.id in self._passages:
                        raise ValueError(f"Duplicate ID: {passage.id}")
                except (TypeError, ValueError) as exc:
                    raise ValueError(f"{path}:{number}: {exc}") from exc
                self._passages[passage.id] = passage
        if not self._passages:
            raise ValueError(f"No passages in {directory}")
        self._index = BM25(self._passages)
        self.authors = frozenset(p.author for p in self._passages.values())

    def fingerprint(self) -> str:
        """Identify the loaded passages and their retrieval order across restarts."""
        digest = hashlib.sha256()
        for passage in self._passages.values():
            digest.update(json.dumps(vars(passage), sort_keys=True).encode())
        return digest.hexdigest()

    def read(self, passage_id: str) -> Passage:
        return self._passages[passage_id]

    def search(self, query: str, top_k: int = 5) -> list[SearchResult]:
        return self._index.search(query, top_k)


def configure(commands):
    for name in ("search", "read"):
        parser = commands.add_parser(name, help=f"{name.title()} corpus passages")
        parser.add_argument("--directory", type=Path, default=DATA)
        if name == "search":
            parser.add_argument("query")
            parser.add_argument("--top-k", type=int, default=5)
        else:
            parser.add_argument("passage_id")
        parser.set_defaults(handler=main, parser=parser)


def main(args):
    from dataclasses import asdict

    parser = args.parser
    if args.command == "search" and args.top_k < 1:
        parser.error("--top-k must be positive")
    corpus = Corpus(args.directory)
    if args.command == "search":
        output = [asdict(hit) for hit in corpus.search(args.query, args.top_k)]
    else:
        try:
            output = asdict(corpus.read(args.passage_id))
        except KeyError:
            parser.error(f"Unknown passage: {args.passage_id}")
    print(json.dumps(output, ensure_ascii=False, indent=2))
