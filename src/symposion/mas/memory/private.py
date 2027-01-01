"""Derive private debate memories from the structured work already done by each speaker."""

from typing import TYPE_CHECKING

from symposion.mas.communication.messages import DebateMessage
from symposion.mas.deliberation.understanding import PeerReading
from symposion.mas.memory.belief_versions import BeliefVersion, belief_updates
from symposion.mas.memory.ownership import MemoryAccess, Ownership, RecordKind
from symposion.mas.memory.records import ArgumentRef, MemoryRecord

if TYPE_CHECKING:
    from symposion.mas.deliberation.beliefs import Belief
    from symposion.mas.runtime import RoundResult, StageResult


def _reading_record(access: MemoryAccess, actor: str, reading: PeerReading,
                    source: DebateMessage, response: DebateMessage) -> MemoryRecord:
    reading.check(actor, source)
    if response.target_message_id != source.id or response.target_refs != (reading.focus_ref,):
        raise ValueError("Private reading differs from the response focus")
    reason_label = "Question and relevance" if reading.focuses_question(source) else "Reason"
    fields = (("Thesis", reading.thesis), (reason_label, reading.reason),
              ("Qualifications", reading.qualifications), ("Uncertainty", reading.uncertainty))
    if (not all(isinstance(value, str) for _, value in fields)
            or not reading.thesis.strip() or not reading.reason.strip()):
        raise ValueError("Invalid private reading fields")
    text = "\n".join(f"{label}: {value}" for label, value in fields if value.strip())
    ownership = Ownership(access.user_id, access.debate_id, response.round_id, RecordKind.PEER_READING,
                          actor, source.sender_id, (source.id,))
    record = MemoryRecord(f"peer_reading/{response.id}", ownership, text,
                          (ArgumentRef(source.id, reading.focus_ref),))
    record.check_write(access, actor)
    return record


def speaker_updates(access: MemoryAccess, result: "StageResult", response: DebateMessage,
                    beliefs: "tuple[Belief, ...] | None",
                    latest: dict[str, BeliefVersion]) -> tuple[MemoryRecord, ...]:
    """Derive the same records on commit and when inspecting one speaker's saved turns."""
    actor = result.agent_id
    if (response is None or response.sender_id != actor or response.round_id != access.next_round - 1
            or response not in access.completed):
        raise ValueError("Missing current publication for private memory")
    records = []
    if reading := result.reading:
        source = next((m for m in access.completed if m.id == reading.message_id), None)
        if source is None:
            raise ValueError("Missing peer reading source")
        records.append(_reading_record(access, actor, reading, source, response))
    if beliefs is not None:
        records.extend(belief_updates(access, response, beliefs, result.revision, latest))
    return tuple(records)


def extract_private_memories(access: MemoryAccess, batch: "RoundResult",
                             previous: tuple[MemoryRecord, ...] = ()) -> tuple[MemoryRecord, ...]:
    """Append each speaker's changes and readings for one complete round.

    The caller supplies the snapshot including the round's publications and
    installs the result only if the entire round commits.
    """
    if not batch.complete:
        raise ValueError("Cannot extract private memories from an incomplete round")
    round_id = access.next_round - 1
    messages = {m.id: m for m in access.completed}
    latest: dict[str, dict[str, BeliefVersion]] = {actor: {} for actor in access.agents}
    for record in previous:
        owner = record.ownership
        if (owner.kind not in (RecordKind.BELIEF, RecordKind.PEER_READING)
                or owner.round_id >= round_id or not access.can_read(owner.author_id, owner)):
            raise ValueError("Expected earlier private memories from this debate")
        if owner.kind is RecordKind.BELIEF:
            if not isinstance(record, BeliefVersion):
                raise ValueError("Expected a versioned belief")
            versions = latest[owner.author_id]
            record.check_link(versions.get(record.belief.id), messages[owner.source_ids[0]])
            versions[record.belief.id] = record
    beliefs = batch.beliefs_after
    if any(r.revision is not None and (r.reading is None or beliefs is None) for r in batch.results):
        raise ValueError("A revision requires a peer reading and a belief snapshot")
    if beliefs is None and not any(result.reading for result in batch.results):
        return previous
    if (tuple(r.agent_id for r in batch.results) != access.agents
            or any(c.round_id != round_id for c in batch.contexts)
            or (beliefs is not None and set(beliefs) != set(access.agents))):
        raise ValueError("Private memories require the current round and roster")

    records = list(previous)
    for result, response in zip(batch.results, batch.messages, strict=True):
        actor = result.agent_id
        after = beliefs[actor] if beliefs is not None else None
        records.extend(speaker_updates(access, result, response, after, latest[actor]))
    if len({r.memory_id for r in records}) != len(records):
        raise ValueError("Duplicate private memory ID")
    return tuple(sorted(records, key=lambda r: (r.ownership.round_id, r.memory_id)))
