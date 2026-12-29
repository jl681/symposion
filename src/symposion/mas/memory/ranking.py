"""Deterministic selection from one speaker's authorized debate snapshot."""

import re
from dataclasses import dataclass, field
from enum import IntEnum
from unicodedata import normalize

from symposion.domain.argument import is_argument_id
from symposion.mas.memory.belief_versions import BeliefVersion
from symposion.mas.memory.ownership import RecordKind
from symposion.mas.memory.records import MemoryRecord
from symposion.mas.memory.retrieval import MemorySource, RetrievalScope


class Match(IntEnum):
    TOPIC = 0
    MESSAGE = 1
    FOCUS = 2


@dataclass(frozen=True)
class RankedMemory:
    record: MemoryRecord = field(repr=False)
    sources: tuple[MemorySource, ...]
    match: Match
    focus_overlap: int
    question_overlap: int

    @property
    def source_round(self) -> int:
        # A reading has one source. All endorsements of an agreement share a round.
        return self.sources[0].round_id

    def sort_key(self):
        return (-self.match, -self.focus_overlap, -self.question_overlap,
                -self.source_round, self.record.memory_id)

    def duplicate_key(self):
        # Preserve distinctions between speakers, private readings and public acts.
        speakers = tuple(sorted(source.sender_id for source in self.sources))
        return (self.record.ownership.kind, speakers, " ".join(self.record.text.split()))


@dataclass(frozen=True)
class MemorySelection:
    """Committed state and selected history remain private to this speaker."""

    user_id: str
    debate_id: str
    agent_id: str
    round_id: int
    active_beliefs: tuple[BeliefVersion, ...] = field(repr=False)
    history: tuple[RankedMemory, ...] = field(repr=False)
    unmatched: tuple[str, ...] = field(default=(), repr=False)
    duplicates: tuple[str, ...] = field(default=(), repr=False)


_READING_LABEL = re.compile(r"^(?:Thesis|Reason|Qualifications|Uncertainty):", re.MULTILINE)
_WORDS = re.compile(r"[\u3400-\u9fff]+|[a-z0-9]+")
_CONNECTIVES = re.compile(r"是否|如果|那么|一个|为什么|什么|如何|可以|还是|仍然|我们|他们|这个")
_STOP = set("""
    a about all an and any are as at be been but by can could did do does even for
    from had has have he her his how if in is it its may no not of on only or our
    she should so still than that the their them then there they this to under was
    we were what when where whether which while who why will with without would you your
""".split())


def _terms(text: str) -> set[str]:
    """Count distinct English words and adjacent Han pairs within each phrase."""
    terms = set()
    for word in _WORDS.findall(normalize("NFKC", text).casefold()):
        if word.isascii():
            if word not in _STOP and not is_argument_id(word):
                terms.add(word)
        else:
            for phrase in _CONNECTIVES.split(word):
                terms.update(phrase[i:i + 2] for i in range(len(phrase) - 1))
    return terms


def select_memories(scope: RetrievalScope, *, top_k: int | None = 3) -> MemorySelection:
    """Use top_k=None when a downstream budget must skip visible or oversized hits."""
    if top_k is not None and (type(top_k) is not int or top_k < 1):
        raise ValueError("Expected a positive integer top_k")

    beliefs = tuple(sorted((r for r in scope.private if isinstance(r, BeliefVersion)),
                           key=lambda r: r.belief.id))
    sources = {s.message_id: s for s in scope.sources}
    query = scope.query
    focus = query.focus
    focus_terms = _terms(query.focus_text)
    question_terms = _terms(query.question) - focus_terms
    hits = []
    unmatched = []
    for record in (*scope.private, *scope.shared):
        if record.ownership.kind is RecordKind.BELIEF:
            continue
        text = record.text
        if record.ownership.kind is RecordKind.PEER_READING:
            text = _READING_LABEL.sub("", text)
        terms = _terms(text)
        focused = len(focus_terms & terms)
        general = len(question_terms & terms)
        if focus is not None and focus in record.refs:
            match = Match.FOCUS
        elif not (focused or general):
            unmatched.append(record.memory_id)
            continue
        elif query.message_id in record.ownership.source_ids:
            match = Match.MESSAGE
        else:
            match = Match.TOPIC
        origin = tuple(sources[key] for key in record.ownership.source_ids)
        hits.append(RankedMemory(record, origin, match, focused, general))

    selected = {}
    duplicates = []
    for hit in sorted(hits, key=RankedMemory.sort_key):
        key = hit.duplicate_key()
        if key in selected:
            duplicates.append(hit.record.memory_id)
            continue
        selected[key] = hit
        if len(selected) == top_k:
            break
    return MemorySelection(scope.user_id, scope.debate_id, scope.agent_id, scope.round_id,
                           beliefs, tuple(selected.values()), tuple(sorted(unmatched)), tuple(duplicates))
