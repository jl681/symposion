"""A completed question-answer exchange shared by dialogue, history and storage."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Answer:
    clarification: str
    interpretation: str
    application: str
    citations: tuple[str, ...]

    @property
    def citation(self):
        """First citation for the single-passage policy."""
        return self.citations[0] if self.citations else None


@dataclass(frozen=True)
class Turn:
    question: str
    answer: Answer
