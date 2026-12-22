"""Validate proposed discussion memories against a completed turn."""

from dataclasses import InitVar, dataclass
from enum import Enum
from typing import TYPE_CHECKING

from symposion.agent.profile import MILL_PROFILE, AgentProfile

if TYPE_CHECKING:
    from symposion.agent.dialogue import Turn


SUBJECTS = MILL_PROFILE.subjects
SOURCE_FIELDS = ("question", "clarification", "interpretation", "application")


class MemoryKind(str, Enum):
    DEFINITION = "definition"
    CLAIM = "claim"
    ARGUMENT = "argument"
    OBJECTION = "objection"
    OPEN_QUESTION = "open_question"


class Commitment(str, Enum):
    ENDORSED = "endorsed"
    TENTATIVE = "tentative"
    HYPOTHETICAL = "hypothetical"
    REPORTED = "reported"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class MemoryCandidate:
    """Untrusted extraction fields. The caller supplies the source turn separately."""

    kind: str
    quote: str
    subject: str
    commitment: str
    source_field: str


@dataclass(frozen=True)
class Memory:
    """Source-checked excerpt. Semantic labels still require evaluation."""

    turn_id: int
    kind: MemoryKind
    quote: str
    subject: str
    commitment: Commitment
    source_field: str

    assistant_id: InitVar[str] = MILL_PROFILE.assistant_id

    def __post_init__(self, assistant_id):
        # Keep the existing serialized excerpt schema.
        object.__setattr__(self, "_speaker", "user" if self.source_field == "question" else assistant_id)

    @property
    def speaker(self) -> str:
        return self._speaker


def validate_memory(candidate: MemoryCandidate, turn: "Turn", *, turn_id: int,
                    profile: AgentProfile = MILL_PROFILE) -> Memory:
    """Check provenance and structural constraints without inferring intent."""
    if type(turn_id) is not int or turn_id < 1:
        raise ValueError("Expected a positive turn ID")

    field = candidate.source_field
    if not isinstance(field, str) or field not in SOURCE_FIELDS:
        raise ValueError("Unknown source field")
    source = turn.question if field == "question" else getattr(turn.answer, field)
    quote = candidate.quote
    if not isinstance(quote, str) or not quote.strip() or quote not in source:
        raise ValueError("Expected a nonempty verbatim quote from the selected field")

    kind = MemoryKind(candidate.kind)
    commitment = Commitment(candidate.commitment)
    subject = candidate.subject
    if subject not in profile.subjects:
        raise ValueError("Unknown subject")
    if subject == "user" and field != "question":
        raise ValueError("User positions require the user's own words")
    if kind is MemoryKind.OPEN_QUESTION and commitment is Commitment.ENDORSED:
        raise ValueError("An open question cannot establish endorsement")

    return Memory(turn_id, kind, quote, subject, commitment, field, profile.assistant_id)
