"""Validated constraints for a dialogue memory query."""

from dataclasses import dataclass

from symposion.memory.structured import MemoryKind

RECALL_KINDS = ("any", *(kind.value for kind in MemoryKind))
EVIDENCE_SCOPES = ("dialogue", "hybrid")
TEMPORAL_INTENTS = ("relevant", "earliest", "latest", "evolution")


@dataclass(frozen=True)
class RecallMemory:
    query: str
    subject: str = "any"
    temporal_intent: str = "relevant"
    kind: str = "any"
    required_term: str = ""
    evidence_scope: str = "dialogue"

    def __post_init__(self):
        if not isinstance(self.query, str) or not self.query.strip():
            raise ValueError("Expected a nonempty recall query")
        if not isinstance(self.required_term, str):
            raise ValueError("Expected a string for required_term")
        if not isinstance(self.subject, str) or not self.subject.strip():
            raise ValueError("Invalid recall subject")
        for field, choices in (("kind", RECALL_KINDS),
                               ("temporal_intent", TEMPORAL_INTENTS),
                               ("evidence_scope", EVIDENCE_SCOPES)):
            if getattr(self, field) not in choices:
                raise ValueError(f"Invalid recall {field}")
