"""A completed question-answer exchange shared by dialogue, history and storage."""

from dataclasses import dataclass

from symposion.agent.actions import Answer


@dataclass(frozen=True)
class Turn:
    question: str
    answer: Answer
