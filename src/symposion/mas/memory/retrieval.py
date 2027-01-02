"""Speaker-local debate retrieval before ranking or prompt construction."""

from dataclasses import dataclass, field

from symposion.mas.communication.context import AgentContext
from symposion.mas.deliberation.understanding import PeerReading
from symposion.mas.memory.belief_versions import BeliefVersion
from symposion.mas.memory.discussion import discussion_state
from symposion.mas.memory.ownership import MemoryAccess, RecordKind
from symposion.mas.memory.records import ArgumentRef, MemoryRecord


@dataclass(frozen=True)
class RetrievalQuery:
    question: str
    stage: str
    message_id: str | None = None
    focus_ref: str | None = None
    focus_text: str = ""
    challenge: str | None = None
    accepted_question: ArgumentRef | None = None

    @property
    def focus(self) -> ArgumentRef | None:
        if self.message_id is None or self.focus_ref is None:
            return None
        return ArgumentRef(self.message_id, self.focus_ref)


@dataclass(frozen=True)
class MemorySource:
    """Provenance of a visible publication, without its full argument."""

    message_id: str
    sender_id: str
    round_id: int


@dataclass(frozen=True)
class RetrievalScope:
    """Unranked candidates for one speaker. Keep this out of public round data."""

    user_id: str
    debate_id: str
    agent_id: str
    round_id: int
    query: RetrievalQuery
    private: tuple[MemoryRecord, ...] = field(repr=False)
    shared: tuple[MemoryRecord, ...] = field(repr=False)
    sources: tuple[MemorySource, ...] = field(repr=False)


def visible_private(access: MemoryAccess, reader: str,
                    records: tuple[MemoryRecord, ...]) -> tuple[MemoryRecord, ...]:
    """Filter before resolving version links, which are local to each debate."""
    return tuple(r for r in records if r.ownership.owner_id == reader
                 and r.ownership.kind in (RecordKind.BELIEF, RecordKind.PEER_READING)
                 and access.can_read(reader, r.ownership))


def current_private(visible: tuple[MemoryRecord, ...]) -> tuple[MemoryRecord, ...]:
    superseded = {r.previous_id for r in visible if isinstance(r, BeliefVersion)}
    return tuple(r for r in visible if not isinstance(r, BeliefVersion)
                 or (r.belief.active and r.memory_id not in superseded))


def visible_shared(access: MemoryAccess, reader: str, records: tuple[MemoryRecord, ...],
                   *, round_id: int | None = None) -> tuple[MemoryRecord, ...]:
    return tuple(r for r in records if (round_id is None or r.ownership.round_id == round_id)
                 and r.ownership.kind in (RecordKind.ISSUE, RecordKind.AGREEMENT)
                 and access.can_read(reader, r.ownership))


def _query(context: AgentContext, reading: PeerReading | None) -> RetrievalQuery:
    """Use the selected public words. Private paraphrases never supply query text."""
    question, stage = context.question, context.stage
    if reading is not None and (context.assignment or not context.peers):
        raise ValueError("A peer reading requires an unassigned peer target")
    if context.assignment:
        task = context.assignment.payload
        return RetrievalQuery(question, stage, task.source_message, task.source_node,
                              task.excerpt, task.challenge)
    if not context.peers:
        return RetrievalQuery(question, stage)

    target = context.target
    graph = target.argument
    if reading is not None:
        reading.check(context.agent_id, target)
    if graph is None:
        return RetrievalQuery(question, stage, target.id, focus_text=target.body)
    ref = reading.focus_ref if reading is not None else graph.main_point.id
    nodes = {node.id: node.text for node in graph.nodes}
    if ref in nodes:
        text = nodes[ref]
    else:
        step = next(step for step in graph.inferences if step.id == ref)
        premises = [nodes[key] for key in step.premises]
        text = "\n".join([*premises, step.warrant, nodes[step.conclusion]])
    original = (ArgumentRef(target.target_message_id, target.target_refs[0])
                if context.accepted_question is not None else None)
    return RetrievalQuery(question, stage, target.id, ref, text, accepted_question=original)


def build_scope(access: MemoryAccess, context: AgentContext, private: tuple[MemoryRecord, ...],
                shared: tuple[MemoryRecord, ...], *, reading: PeerReading | None = None) -> RetrievalScope:
    """Use the full committed inbox before any model-facing window is applied."""
    actor = context.agent_id
    if actor not in access.agents or context.round_id != access.next_round:
        raise ValueError("Expected a current debate speaker and round")
    assignments = (context.assignment,) if context.assignment else ()
    if access.topology in ("centralized", "hybrid") and context.round_id > 1 and not assignments:
        raise ValueError("A chaired response requires an assignment")
    if context.inbox != access.inbox(actor, assignments):
        raise ValueError("Retrieval context differs from the speaker's committed inbox")
    if context.accepted_question is not None:
        original = discussion_state(access, actor).original_question(context.target, actor)
        if original is None or context.accepted_question != original.text:
            raise ValueError("Acceptance differs from the original question")

    query = _query(context, reading)
    history = visible_private(access, actor, private)
    versions = {r.memory_id: r for r in history if isinstance(r, BeliefVersion)}
    own = current_private(history)
    common = visible_shared(access, actor, shared)
    publications = {}
    for record in (*own, *common):
        sources = record.sources_for(access, actor)
        for message in sources:
            publications[message.id] = MemorySource(message.id, message.sender_id, message.round_id)
        if record.ownership.kind is RecordKind.BELIEF:
            if not isinstance(record, BeliefVersion):
                raise ValueError("Expected a versioned belief")
            # The trigger points into a peer message, separate from the author's own claim.
            record.check_link(versions.get(record.previous_id), sources[0])
    return RetrievalScope(access.user_id, access.debate_id, actor, access.next_round, query,
                          own, common, tuple(publications.values()))
