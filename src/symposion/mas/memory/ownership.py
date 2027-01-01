"""Access to debate records at a committed round boundary.

The runtime supplies identities and committed messages. Model output supplies
neither permissions nor actor identities. All grants expire with this debate.
"""

from dataclasses import dataclass
from enum import Enum

from symposion.mas.communication.messages import DebateMessage, Message, build_inbox


class RecordKind(Enum):
    HISTORY = "history"
    PEER_READING = "peer_reading"
    BELIEF = "belief"
    AGREEMENT = "agreement"
    ISSUE = "issue"
    USER_VIEW = "user_view"


class Scope(Enum):
    PRIVATE = "private"
    DEBATE = "debate"
    USER = "user"


@dataclass(frozen=True)
class Ownership:
    """Metadata shared by different payloads. The subject can differ from the author."""

    user_id: str
    debate_id: str
    round_id: int
    kind: RecordKind
    author_id: str
    subject_id: str
    source_ids: tuple[str, ...] = ()
    readers: tuple[str, ...] = ()

    def __post_init__(self):
        if not isinstance(self.kind, RecordKind):
            raise ValueError("Unknown memory kind")
        if type(self.round_id) is not int or self.round_id < 1:
            raise ValueError("Expected a positive memory round")
        for value in (self.user_id, self.debate_id, self.author_id, self.subject_id):
            if not isinstance(value, str) or not value.strip():
                raise ValueError("Expected nonempty memory identities")
        for ids in (self.source_ids, self.readers):
            if (not isinstance(ids, tuple) or any(not isinstance(i, str) or not i.strip() for i in ids)
                    or len(set(ids)) != len(ids)):
                raise ValueError("Expected distinct memory IDs")
        if self.readers and self.scope is not Scope.USER:
            raise ValueError("Only user views allow explicit grants")
        if self.scope is Scope.USER and self.source_ids:
            raise ValueError("User views require user authorship")

    @property
    def scope(self):
        if self.kind is RecordKind.USER_VIEW:
            return Scope.USER
        if self.kind in (RecordKind.AGREEMENT, RecordKind.ISSUE):
            return Scope.DEBATE
        return Scope.PRIVATE

    @property
    def owner_id(self):
        if self.scope is Scope.USER:
            return self.user_id
        if self.scope is Scope.DEBATE:
            return self.debate_id
        return self.author_id


@dataclass(frozen=True)
class MemoryAccess:
    """Trusted snapshot. User and runtime roles are distinct from philosopher IDs."""

    user_id: str
    debate_id: str
    agents: tuple[str, ...]
    topology: str
    next_round: int
    completed: tuple[DebateMessage, ...]
    explicit_targets: bool = False

    def __post_init__(self):
        if self.topology not in ("independent", "decentralized", "centralized", "hybrid"):
            raise ValueError("Unknown memory topology")
        if type(self.explicit_targets) is not bool or (self.explicit_targets and self.topology != "decentralized"):
            raise ValueError("Invalid target selection protocol")
        if not all(isinstance(i, str) and i.strip() for i in (self.user_id, self.debate_id)):
            raise ValueError("Expected user and debate IDs")
        if type(self.next_round) is not int or self.next_round < 1:
            raise ValueError("Expected a positive round")
        object.__setattr__(self, "agents", tuple(self.agents))
        object.__setattr__(self, "completed", tuple(self.completed))
        if (len(self.agents) < 2 or any(not isinstance(i, str) or not i.strip() for i in self.agents)
                or len(set(self.agents)) != len(self.agents)
                or set(self.agents) & {"chair", "user", "@runtime"}):
            raise ValueError("Invalid memory roster")
        if self.completed:
            if any(not isinstance(m, DebateMessage) or m.round_id >= self.next_round
                   or m.sender_id not in self.agents
                   or not set(m.recipient_ids) <= {*self.agents, "chair"} for m in self.completed):
                raise ValueError("Expected committed publications from this roster")
            for agent in self.agents:
                self.inbox(agent)

    def inbox(self, actor: str, assignments=()) -> tuple[Message, ...]:
        """Project public messages using the same routes as live delivery."""
        if self.topology == "independent":
            if assignments or self.completed:
                raise ValueError("Independent agents cannot exchange messages")
            return ()
        if actor not in self.agents and not (
                actor == "chair" and self.topology in ("centralized", "hybrid")):
            return ()
        return build_inbox(actor, self.completed + tuple(assignments),
                           round_id=self.next_round, topology=self.topology, explicit_targets=self.explicit_targets)

    def visible_publications(self, actor: str) -> tuple[DebateMessage, ...]:
        """A reader sees their own publications and those delivered to them."""
        if actor == "@runtime":
            return self.completed
        delivered = {m.id for m in self.inbox(actor)}
        return tuple(m for m in self.completed if m.sender_id == actor or m.id in delivered)

    def _visible_sources(self, actor, record):
        # A private turn can use its own publication and earlier deliveries.
        # Shared records are assembled after the entire round commits.
        return {m.id for m in self.visible_publications(actor) if m.round_id <= record.round_id
                and (m.sender_id == actor or record.scope is Scope.DEBATE or m.round_id < record.round_id)}

    def can_publish(self, actor: str, record: Ownership) -> bool:
        """Authorize metadata only. MemoryRecord verifies the claims and endorsements."""
        if (record.scope is not Scope.DEBATE or actor != "@runtime"
                or record.author_id != actor or not self._current(record)
                or not record.source_ids or self.topology == "independent"):
            return False
        sources = [m for m in self.completed
                   if m.id in record.source_ids and m.round_id <= record.round_id]
        return (len(sources) == len(record.source_ids)
                and (record.kind is RecordKind.ISSUE
                     or {m.sender_id for m in sources} == set(self.agents)))

    def _current(self, record):
        return (record.user_id == self.user_id and record.debate_id == self.debate_id
                and record.round_id < self.next_round)

    def can_write(self, actor: str, record: Ownership) -> bool:
        """Authorize authorship of a committed record, including historical versions."""
        if not self._current(record) or actor != record.author_id:
            return False
        if record.scope is Scope.DEBATE:
            return self.can_publish(actor, record)
        if record.scope is Scope.USER:
            return (actor == record.subject_id == "user"
                    and set(record.readers) <= set(self.agents))
        if actor not in self.agents:
            return False
        if record.kind is RecordKind.PEER_READING:
            return (record.subject_id in self.agents and record.subject_id != actor
                    and bool(record.source_ids) and set(record.source_ids) <= {
                        m.id for m in self.inbox(actor) if isinstance(m, DebateMessage)
                        and m.sender_id == record.subject_id and m.round_id < record.round_id})
        return (record.subject_id == actor and
                (not record.source_ids or set(record.source_ids) <= self._visible_sources(actor, record)))

    def can_read(self, actor: str, record: Ownership) -> bool:
        if not self.can_write(record.author_id, record):
            return False
        if record.scope is Scope.PRIVATE:
            return actor == record.owner_id
        if record.scope is Scope.USER:
            return actor == "user" or actor in record.readers
        return actor == "@runtime" or set(record.source_ids) <= self._visible_sources(actor, record)
