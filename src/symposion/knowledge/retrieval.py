"""In-memory BM25 for small English text collections."""

import math
import re
from collections import Counter
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from symposion.knowledge.corpus import Passage

WORD = re.compile(r"[a-z0-9]+", re.ASCII | re.IGNORECASE)


@dataclass(frozen=True)
class SearchResult:
    id: str
    title: str
    chapter: str
    snippet: str
    score: float


def snippet(text, terms):
    pos = next(m.start() for m in WORD.finditer(text) if m.group().lower() in terms)
    start = max(0, pos - 60)
    end = start + 180
    return ("…" if start else "") + text[start:end] + ("…" if end < len(text) else "")


class BM25:
    def __init__(self, passages: dict[str, "Passage"]):
        self.passages = passages
        self.counts = {}
        self.df = Counter()
        for key, passage in passages.items():
            counts = Counter(word.lower() for word in WORD.findall(passage.text))
            self.counts[key] = counts
            self.df.update(counts.keys())
        self.avg_length = sum(c.total() for c in self.counts.values()) / len(passages)

    def search(self, query: str, top_k: int = 5) -> list[SearchResult]:
        if top_k < 1:
            raise ValueError("top_k must be positive")
        terms = sorted({word.lower() for word in WORD.findall(query)})
        k1, b = 1.2, 0.75
        n = len(self.passages)
        scores = {}
        for key, counts in self.counts.items():
            for term in terms:
                tf = counts[term]
                if not tf:
                    continue
                df = self.df[term]
                idf = math.log1p((n - df + 0.5) / (df + 0.5))
                norm = k1 * (1 - b + b * counts.total() / self.avg_length)
                scores[key] = scores.get(key, 0) + idf * tf * (k1 + 1) / (tf + norm)
        ranked = sorted(scores, key=lambda key: (-scores[key], key))
        results = []
        for key in ranked[:top_k]:
            p = self.passages[key]
            results.append(SearchResult(key, p.title, p.chapter, snippet(p.text, terms), scores[key]))
        return results
