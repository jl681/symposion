"""Debate memory records and their links to committed public evidence."""

from dataclasses import dataclass

from symposion.domain.argument import ArgumentBasis, NodeRole, is_argument_id
from symposion.mas.communication.messages import DebateMessage, validate_target_refs
from symposion.mas.memory.ownership import MemoryAccess, Ownership, RecordKind, Scope


@dataclass(frozen=True)
class ArgumentRef:
    """A node or inference ID is meaningful only within its source message."""

    message_id: str
    ref_id: str

    def __post_init__(self):
        if not isinstance(self.message_id, str) or not self.message_id.strip():
            raise ValueError("Expected a source message ID")
        if not is_argument_id(self.ref_id):
            raise ValueError("Invalid memory argument reference")


@dataclass(frozen=True)
class MemoryRecord:
    """Ownership identifies the author, subject and round of the record.

    Resolve the original speakers and publication rounds from the committed
    messages. A peer's private interpretation can be written a round later.
    """

    memory_id: str
    ownership: Ownership
    text: str
    refs: tuple[ArgumentRef, ...] = ()

    def __post_init__(self):
        if not all(isinstance(s, str) and s.strip() for s in (self.memory_id, self.text)):
            raise ValueError("Expected a memory ID and nonempty text")
        if not isinstance(self.ownership, Ownership):
            raise ValueError("Expected memory ownership")
        if (not isinstance(self.refs, tuple) or any(not isinstance(r, ArgumentRef) for r in self.refs)
                or len(set(self.refs)) != len(self.refs)):
            raise ValueError("Expected distinct memory argument references")
        sources = self.ownership.source_ids
        if any(r.message_id not in sources for r in self.refs):
            raise ValueError("Argument reference outside memory sources")
        if self.ownership.kind in (RecordKind.PEER_READING, RecordKind.BELIEF):
            if len(sources) != 1 or len(self.refs) != 1:
                raise ValueError("A reading or belief requires one source and one focus")
        if self.ownership.scope is Scope.DEBATE and not sources:
            raise ValueError("Shared memory requires public sources")

    def check_write(self, access: MemoryAccess, writer: str) -> None:
        """Check the writer and provenance before accepting a proposed record."""
        if not access.can_write(writer, self.ownership):
            raise PermissionError("Cannot write this debate memory")
        self._resolve(access)

    def sources_for(self, access: MemoryAccess, reader: str) -> tuple[DebateMessage, ...]:
        """Check visibility before inspecting graphs, including on a later read."""
        if not access.can_read(reader, self.ownership):
            raise PermissionError("Cannot read this debate memory")
        return self._resolve(access)

    def _resolve(self, access: MemoryAccess) -> tuple[DebateMessage, ...]:
        by_id = {m.id: m for m in access.completed}
        sources = tuple(by_id[key] for key in self.ownership.source_ids)
        if self.ownership.scope is Scope.DEBATE:
            self._check_shared_sources(sources)
            return sources
        for message in sources:
            refs = tuple(r.ref_id for r in self.refs if r.message_id == message.id)
            graph = message.argument
            if self.ownership.kind is RecordKind.PEER_READING:
                validate_target_refs(refs, message, reader_id=self.ownership.author_id)
            elif self.ownership.kind is RecordKind.BELIEF:
                if message.sender_id != self.ownership.author_id or graph is None or not any(
                        node.id in refs and node.role is not NodeRole.QUESTION
                        and node.basis is not ArgumentBasis.TEXTUAL for node in graph.nodes):
                    raise ValueError("A belief must cite the author's own non-textual claim")
            elif refs and (graph is None or not set(refs) <= graph.ref_ids):
                raise ValueError("Unknown argument reference in memory source")
        return sources

    def _check_shared_sources(self, sources: tuple[DebateMessage, ...]) -> None:
        """Access checks establish the roster. Check what each speaker actually published."""
        issue = self.ownership.kind is RecordKind.ISSUE
        if self.ownership.subject_id != self.ownership.debate_id:
            raise ValueError("Shared records must describe the debate")
        if issue and len(sources) != 1:
            raise ValueError("Each issue requires one public question")
        if (len({m.sender_id for m in sources}) != len(sources)
                or len(self.refs) != len(sources)):
            raise ValueError("Expected one public reference per speaker")
        for message in sources:
            if message.round_id != self.ownership.round_id or message.argument is None:
                raise ValueError("Shared evidence requires structured publications from the same round")
            refs = [r.ref_id for r in self.refs if r.message_id == message.id]
            if len(refs) != 1:
                raise ValueError("Expected one reference per public source")
            nodes = message.argument.questions if issue else message.argument.nodes
            if not any(n.id == refs[0] and n.text == self.text for n in nodes):
                raise ValueError("Shared text must match its public source exactly")
            if not issue and refs[0] not in message.endorsed_refs:
                raise ValueError("Missing explicit public endorsement")
