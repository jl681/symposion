from dataclasses import dataclass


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
        return self.citations[0]
