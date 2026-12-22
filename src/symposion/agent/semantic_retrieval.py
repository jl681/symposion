"""Exact cosine search over the quotes of a supplied collection of memories."""

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from symposion.agent.actions import RecallMemory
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


def matches_intent(memory: Memory, intent: RecallMemory) -> bool:
    """Apply explicit constraints without inferring intent from question wording."""
    return (
        (intent.subject == "any" or memory.subject == intent.subject)
        and (intent.subject != "user" or memory.source_field == "question")
        and (intent.kind == "any" or memory.kind.value == intent.kind)
        and intent.required_term.strip().casefold() in memory.quote.casefold()
    )


def _select_dialogue(hits, intent, top_k, documents):
    timing = intent.temporal_intent
    # Keep a repeated statement's latest occurrence when looking for current views.
    by_quote = {}
    for hit in hits:
        m = hit.memory
        key = (m.subject, m.commitment, m.kind, m.source_field, m.quote.strip())
        previous = by_quote.get(key)
        if (previous is None
                or (timing == "latest" and m.turn_id > previous.memory.turn_id)
                or (timing == "earliest" and m.turn_id < previous.memory.turn_id)):
            by_quote[key] = hit
    unique = list(by_quote.values())
    if timing in ("earliest", "latest"):
        # Reorder only the semantic shortlist. K=1 still compares two candidates.
        shortlist = unique[:max(2, top_k)]
        shortlist.sort(key=lambda h: h.memory.turn_id, reverse=timing == "latest")
        return shortlist[:top_k]
    if timing != "evolution" or len(unique) < 2 or top_k == 1:
        return unique[:top_k]

    # Keep the best query match. Seek related evidence from other turns
    # using the same passage vectors, without another model invocation.
    best = unique[0]
    anchor = documents[best.memory]

    def relevance(hit):
        similarity = math.fsum(x * y for x, y in zip(anchor, documents[hit.memory], strict=True))
        return (hit.score + similarity) / 2

    selected = [best]
    turns = {best.memory.turn_id}
    for hit in sorted(unique[1:], key=relevance, reverse=True):
        if hit.memory.turn_id not in turns:
            selected.append(hit)
            turns.add(hit.memory.turn_id)
            if len(selected) == top_k:
                break
    return sorted(selected, key=lambda hit: hit.memory.turn_id)


def retrieve_memories(question: str, memories: Sequence[Memory], encode: Encoder,
                      *, top_k: int = 3, intent: RecallMemory | None = None) -> list[MemoryHit]:
    """Rank by cosine, optionally selecting conversation evidence before truncation."""
    if not question.strip():
        raise ValueError("Expected a nonempty question")
    if type(top_k) is not int or top_k < 1:
        raise ValueError("Expected a positive integer top_k")
    if intent is not None:
        memories = [m for m in memories if matches_intent(m, intent)]
    if not memories:
        return []

    # Anchor rewritten queries to the current request rather than the last topic.
    if intent and intent.query.strip() != question.strip():
        question = f"{question.strip()}\n{intent.query.strip()}"
    vectors = encode(question, [memory.quote for memory in memories])
    if len(vectors) != len(memories) + 1:
        raise ValueError("Expected one query embedding followed by one per memory")
    query = unit_vector(vectors[0])
    hits = []
    documents = {}
    for memory, vector in zip(memories, vectors[1:], strict=True):
        document = unit_vector(vector)
        if intent is not None:
            documents[memory] = document
        score = math.fsum(q * d for q, d in zip(query, document, strict=True))
        hits.append(MemoryHit(memory, score))
    hits.sort(key=lambda hit: hit.score, reverse=True)
    if intent is not None:
        return _select_dialogue(hits, intent, top_k, documents)
    return hits[:top_k]
