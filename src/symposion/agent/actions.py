from dataclasses import dataclass

from symposion.agent.structured_memory import MemoryKind

RECALL_KINDS = ("any", *(kind.value for kind in MemoryKind))
EVIDENCE_SCOPES = ("dialogue", "hybrid")
TEMPORAL_INTENTS = ("relevant", "earliest", "latest", "evolution")


@dataclass(frozen=True)
class Search:
    query: str


@dataclass(frozen=True)
class Read:
    passage_id: str


@dataclass(frozen=True)
class Answer:
    clarification: str
    interpretation: str
    application: str
    citations: tuple[str, ...]

    @property
    def citation(self):
        """First citation for the single-passage demo."""
        return self.citations[0] if self.citations else None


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


@dataclass(frozen=True)
class AnswerFromMemory:
    text: str


@dataclass(frozen=True)
class ActionBatch:
    """Multiple independent actions proposed by a single model decision."""

    actions: tuple[object, ...]
