"""Ranked retrieval metrics. Unjudged items receive no gain."""

from math import log2


def dcg(grades):
    return sum((2 ** grade - 1) / log2(rank + 1)
               for rank, grade in enumerate(grades, 1))


def score(ids, judgments, k):
    if k < 1:
        raise ValueError("Cutoff must be positive")
    top = ids[:k]
    grades = [judgments.get(key, 0) for key in top]
    relevant = sum(g > 0 for g in judgments.values())
    ranks = [rank for rank, grade in enumerate(grades, 1) if grade > 0]
    ideal = dcg(sorted(judgments.values(), reverse=True)[:k])
    return {
        "precision": len(ranks) / k,
        "recall": len(ranks) / relevant if relevant else None,
        "ndcg": dcg(grades) / ideal if ideal else None,
        "rr": 1 / ranks[0] if ranks else 0,
        "hit": int(bool(ranks)),
        "judged_fraction": sum(key in judgments for key in top) / len(top) if top else None,
    }
