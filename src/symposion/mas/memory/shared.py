"""Round-scoped issues and agreements derived solely from published arguments."""

from symposion.mas.memory.ownership import MemoryAccess, Ownership, RecordKind
from symposion.mas.memory.records import ArgumentRef, MemoryRecord


def extract_shared_memories(access: MemoryAccess) -> tuple[MemoryRecord, ...]:
    """Derive one round of evidence. Absence of a publication makes no new claim."""
    round_id = access.next_round - 1
    messages = sorted((m for m in access.completed if m.round_id == round_id), key=lambda m: m.id)
    if not messages:
        return ()
    if sorted(m.sender_id for m in messages) != sorted(access.agents):
        raise ValueError("Shared memory requires one publication per speaker")

    def record(kind: RecordKind, text: str, refs: tuple[ArgumentRef, ...]) -> MemoryRecord:
        sources = tuple(r.message_id for r in refs)
        owner = Ownership(access.user_id, access.debate_id, round_id, kind,
                          "@runtime", access.debate_id, sources)
        key = f"{kind.value}/{refs[0].message_id}/{refs[0].ref_id}"
        memory = MemoryRecord(key, owner, text, refs)
        memory.check_write(access, "@runtime")
        return memory

    records = []
    endorsements: dict[str, list[ArgumentRef]] = {}
    for message in messages:
        graph = message.argument
        if graph is None:
            continue
        for node in graph.questions:
            ref = ArgumentRef(message.id, node.id)
            records.append(record(RecordKind.ISSUE, node.text, (ref,)))
        for node in graph.nodes:
            if node.id in message.endorsed_refs:
                endorsements.setdefault(node.text, []).append(ArgumentRef(message.id, node.id))

    for text, refs in endorsements.items():
        if len(refs) == len(access.agents):
            records.append(record(RecordKind.AGREEMENT, text, tuple(refs)))
    return tuple(records)
