from dataclasses import dataclass

from symposion.domain.argument import Argument, is_argument_id
from symposion.domain.turn import Answer
from symposion.memory.intent import EVIDENCE_SCOPES, RECALL_KINDS, TEMPORAL_INTENTS, RecallMemory


@dataclass(frozen=True)
class Search:
    query: str


@dataclass(frozen=True)
class Read:
    passage_id: str


@dataclass(frozen=True)
class StructuredAnswer(Answer):
    """A terminal answer whose only content is a rendered argument graph."""

    argument: Argument
    target_refs: tuple[str, ...] = ()
    endorsed_refs: tuple[str, ...] = ()

    def __post_init__(self):
        if not isinstance(self.argument, Argument):
            raise ValueError("Structured answer requires an Argument")
        if self.clarification or self.interpretation or self.application:
            raise ValueError("Structured answer cannot contain free text fields")
        citations = tuple(self.citations)
        if citations != self.argument.passage_ids:
            raise ValueError("Structured answer citations must match node citations")
        object.__setattr__(self, "citations", citations)
        if not isinstance(self.target_refs, (tuple, list)):
            raise ValueError("Expected a list for target_refs")
        refs = tuple(self.target_refs)
        if any(not is_argument_id(ref) for ref in refs):
            raise ValueError("Invalid target reference")
        if len(set(refs)) != len(refs):
            raise ValueError("Duplicate target references")
        object.__setattr__(self, "target_refs", refs)
        object.__setattr__(self, "endorsed_refs", self.argument.validate_endorsements(self.endorsed_refs))


@dataclass(frozen=True)
class AnswerFromMemory:
    text: str


@dataclass(frozen=True)
class ActionBatch:
    """Multiple independent actions proposed by a single model decision."""

    actions: tuple[object, ...]
