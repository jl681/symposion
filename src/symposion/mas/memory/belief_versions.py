"""Immutable, debate-local versions of one speaker's commitments."""

from dataclasses import dataclass, field

from symposion.mas.communication.messages import DebateMessage
from symposion.mas.deliberation.beliefs import Belief, Operation, Revision, initialize
from symposion.mas.memory.ownership import MemoryAccess, Ownership, RecordKind
from symposion.mas.memory.records import ArgumentRef, MemoryRecord


@dataclass(frozen=True, kw_only=True)
class BeliefVersion(MemoryRecord):
    """One published change. The belief describes the state immediately afterwards.

    On withdrawal, text holds the public withdrawal and belief.claim preserves
    the withdrawn words. Trigger identifies the peer focus, separate from refs
    which point to the author's own publication.
    """

    belief: Belief
    version: int
    previous_id: str | None = None
    operation: Operation | None = None
    trigger: ArgumentRef | None = None
    reason: str = field(default="", repr=False)

    def check_link(self, previous: "BeliefVersion | None", source: DebateMessage) -> None:
        """Check the chain separately from the author's and peer's two local references."""
        if (self.memory_id != f"belief/{self.belief.id}/v{self.version}"
                or self.refs != (ArgumentRef(self.belief.source_message, self.belief.source_ref),)
                or source.round_id != self.ownership.round_id or source.sender_id != self.ownership.author_id
                or source.argument is None or not any(
                    n.id == self.belief.source_ref and n.text == self.text for n in source.argument.nodes)):
            raise ValueError("Belief version differs from its publication")
        if previous is None:
            if (self.version != 1 or self.previous_id is not None or self.operation is not None
                    or self.trigger is not None or source.round_id != 1 or self.belief not in initialize(source)):
                raise ValueError("Expected an opening belief version")
            return
        if (self.previous_id != previous.memory_id or self.version != previous.version + 1
                or self.ownership.round_id <= previous.ownership.round_id or not previous.belief.active
                or self.belief.id != previous.belief.id or self.belief.role != previous.belief.role):
            raise ValueError("Broken belief version history")
        if (self.trigger is None or self.trigger.message_id != source.target_message_id
                or (self.trigger.ref_id,) != source.target_refs):
            raise ValueError("Belief version differs from the peer focus")
        withdrawn = self.operation is Operation.RETRACT
        if (self.operation in (None, Operation.RETAIN) or self.belief.active == withdrawn
                or self.text == previous.belief.claim
                or self.belief.claim != (previous.belief.claim if withdrawn else self.text)):
            raise ValueError("Invalid change to the previous belief")


def _version(access: MemoryAccess, message: DebateMessage, belief: Belief,
             previous: BeliefVersion | None = None, revision: Revision | None = None) -> BeliefVersion:
    actor = message.sender_id
    number = previous.version + 1 if previous else 1
    ownership = Ownership(access.user_id, access.debate_id, message.round_id, RecordKind.BELIEF,
                          actor, actor, (message.id,))
    record = BeliefVersion(
        memory_id=f"belief/{belief.id}/v{number}", ownership=ownership,
        text=revision.statement if revision else belief.claim,
        refs=(ArgumentRef(belief.source_message, belief.source_ref),),
        belief=belief, version=number, previous_id=previous.memory_id if previous else None,
        operation=revision.operation if revision else None,
        trigger=ArgumentRef(revision.trigger_message, revision.trigger_ref) if revision else None,
        reason=revision.reason if revision else "",
    )
    record.check_write(access, actor)
    record.check_link(previous, message)
    return record


def belief_updates(access: MemoryAccess, message: DebateMessage, after: tuple[Belief, ...],
                   revision: Revision | None, latest: dict[str, BeliefVersion]) -> tuple[BeliefVersion, ...]:
    """Verify the incoming snapshot against the committed versions before appending."""
    if message.round_id == 1:
        if latest or revision or message.argument is None or after != initialize(message):
            raise ValueError("Belief snapshot differs from the opening")
        return tuple(_version(access, message, belief) for belief in after)

    if revision is None:
        raise ValueError("Expected a revision for an existing belief snapshot")
    # The graph may list t1 before a1 while memory records are sorted by ID.
    # Match by stable belief ID, never by the order of the stored versions.
    if (len(latest) != len(revision.before)
            or {b.id: b for b in revision.before} != {key: v.belief for key, v in latest.items()}):
        raise ValueError("Revision starts from a stale belief version")
    if revision.apply(revision.before, message) != after:
        raise ValueError("Belief snapshot differs from the applied revision")
    if revision.operation is None:
        if any(b.active for b in after):
            raise ValueError("Missing decision for active beliefs")
        return ()
    previous = latest.get(revision.belief_id)
    if previous is None or not previous.belief.active:
        raise ValueError("Revision requires an active predecessor")
    if revision.operation is Operation.RETAIN:
        return ()
    changed = next(b for b in after if b.id == revision.belief_id)
    return (_version(access, message, changed, previous, revision),)
