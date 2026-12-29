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
