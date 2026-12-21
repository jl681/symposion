"""Exact cosine search over the quotes of a supplied collection of memories."""

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from symposion.agent.structured_memory import Memory

Vector = Sequence[float]
Encoder = Callable[[str, list[str]], Sequence[Vector]]


@dataclass(frozen=True)
class MemoryHit:
    memory: Memory
    score: float


def unit_vector(vector: Vector) -> tuple[float, ...]:
    values = tuple(float(x) for x in vector)
    norm = math.hypot(*values)
    if not norm or not math.isfinite(norm):
        raise ValueError("Expected a finite nonzero embedding")
    return tuple(x / norm for x in values)


def retrieve_memories(question: str, memories: Sequence[Memory], encode: Encoder,
                      *, top_k: int = 3) -> list[MemoryHit]:
    """Encode the question and all quotes together. Ties retain input order."""
    if not question.strip():
        raise ValueError("Expected a nonempty question")
    if type(top_k) is not int or top_k < 1:
        raise ValueError("Expected a positive integer top_k")
    if not memories:
        return []

    vectors = encode(question, [memory.quote for memory in memories])
    if len(vectors) != len(memories) + 1:
        raise ValueError("Expected one query embedding followed by one per memory")
    query = unit_vector(vectors[0])
    hits = []
    for memory, vector in zip(memories, vectors[1:], strict=True):
        document = unit_vector(vector)
        score = math.fsum(q * d for q, d in zip(query, document, strict=True))
        hits.append(MemoryHit(memory, score))
    return sorted(hits, key=lambda hit: hit.score, reverse=True)[:top_k]
