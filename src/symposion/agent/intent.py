"""Turn-level intent and observable evidence checks, independent of tool choice."""

from dataclasses import dataclass
from enum import Enum
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from symposion.agent.actions import Answer
    from symposion.agent.state import State


class TaskType(str, Enum):
    REMEMBER = "remember"
    RECALL = "recall"
    EXPLAIN = "explain"
    COMPARE = "compare"
    DISCUSS = "discuss"


class EvidenceScope(str, Enum):
    DIALOGUE = "dialogue"
    CORPUS = "corpus"
    HYBRID = "hybrid"


class DialogueSource(str, Enum):
    NONE = "none"
    CURRENT = "current"
    RECENT = "recent"
    OLDER = "older"


@dataclass(frozen=True)
class TaskIntent:
    """The question supplies the objective. These fields describe its evidence needs."""

    task_type: TaskType
    evidence_scope: EvidenceScope
    dialogue_source: DialogueSource
    needs_clarification: bool = False

    def __post_init__(self):
        for name, enum in (("task_type", TaskType), ("evidence_scope", EvidenceScope),
                           ("dialogue_source", DialogueSource)):
            object.__setattr__(self, name, enum(getattr(self, name)))
        if type(self.needs_clarification) is not bool:
            raise ValueError("needs_clarification must be a boolean")
        if (self.evidence_scope == EvidenceScope.CORPUS) != (self.dialogue_source == DialogueSource.NONE):
            raise ValueError("Only corpus-only tasks use dialogue_source=none")
        if self.task_type == TaskType.REMEMBER and self.dialogue_source != DialogueSource.CURRENT:
            raise ValueError("Remember requires the current user statement")
        if self.task_type == TaskType.RECALL and self.dialogue_source not in (
                DialogueSource.RECENT, DialogueSource.OLDER):
            raise ValueError("Recall requires recent or older dialogue")

    @staticmethod
    def schema():
        properties = {
            "task_type": {"type": "string", "enum": [v.value for v in TaskType]},
            "evidence_scope": {"type": "string", "enum": [v.value for v in EvidenceScope]},
            "dialogue_source": {"type": "string", "enum": [v.value for v in DialogueSource]},
            "needs_clarification": {"type": "boolean"},
        }
        return dict(type="object", properties=properties, required=list(properties),
                    additionalProperties=False)

    @classmethod
    def from_dict(cls, data):
        if not isinstance(data, dict) or data.keys() != cls.schema()["properties"].keys():
            raise ValueError("Expected exactly the task intent fields")
        return cls(**data)


@dataclass(frozen=True)
class GoalCheck:
    """Observable prerequisites only. No judgment about the meaning of an answer."""

    pending: tuple[str, ...]
    evidence_gaps: tuple[str, ...]


def check_goal(state: "State", answer: "Answer | None" = None, *, has_history=False) -> GoalCheck:
    intent = state.task_intent
    if intent is None:
        raise ValueError("Goal checks require an explicit task intent")
    pending, gaps = [], []
    if intent.needs_clarification:
        pending.append("clarification")
    if intent.dialogue_source == DialogueSource.CURRENT and not state.question.strip():
        gaps.append("missing_statement")
    if intent.dialogue_source == DialogueSource.RECENT and not has_history:
        gaps.append("missing_history")
    if intent.dialogue_source == DialogueSource.OLDER:
        if state.recall_intent is None:
            pending.append("recall_memory")
        elif not state.recalled:
            gaps.append("no_recalled_evidence")
    if intent.evidence_scope in (EvidenceScope.CORPUS, EvidenceScope.HYBRID):
        if not state.read_ids:
            pending.append("read_corpus")
        if answer is not None:
            ids = answer.citations
            if not ids or len(set(ids)) != len(ids) or not set(ids) <= state.read_ids:
                pending.append("valid_citations")
    if answer is None:
        pending.append("answer")
    return GoalCheck(tuple(pending), tuple(gaps))
