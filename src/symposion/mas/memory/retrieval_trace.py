"""Private decisions made while packing one answer. Never copy prompt text here."""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class PackingDecision:
    memory_id: str
    outcome: str
    chars: int = 0
    rank: int | None = None
    match: str | None = None
    focus_overlap: int = 0
    question_overlap: int = 0

    def __post_init__(self):
        if self.outcome not in ("included", "window", "revision", "budget", "top_k", "duplicate", "no_match"):
            raise ValueError("Unknown packing outcome")
        if not isinstance(self.memory_id, str) or not self.memory_id:
            raise ValueError("Invalid candidate ID")
        if any(type(n) is not int or n < 0 for n in (self.chars, self.focus_overlap, self.question_overlap)):
            raise ValueError("Invalid retrieval counters")
        if (self.chars > 0) != (self.outcome in ("included", "budget")):
            raise ValueError("Unexpected packing cost")
        if self.rank is None:
            if self.match is not None or self.focus_overlap or self.question_overlap:
                raise ValueError("Unexpected match on unranked record")
        elif type(self.rank) is not int or self.rank < 1 or self.match not in ("focus", "message", "topic"):
            raise ValueError("Invalid history rank")


@dataclass(frozen=True)
class RetrievalTrace:
    debate_id: str
    agent_id: str
    round_id: int
    scripted: bool
    decisions: tuple[PackingDecision, ...] = field(repr=False)

    def __post_init__(self):
        if type(self.scripted) is not bool or type(self.round_id) is not int or self.round_id < 1:
            raise ValueError("Invalid retrieval turn")
        if len({d.memory_id for d in self.decisions}) != len(self.decisions):
            raise ValueError("Duplicate retrieval candidate")
        ranks = [d.rank for d in self.decisions if d.rank is not None]
        if ranks != list(range(1, len(ranks) + 1)):
            raise ValueError("Invalid retrieval order")

    @classmethod
    def from_dict(cls, data):
        if not isinstance(data, dict) or not isinstance(data.get("decisions"), list):
            raise ValueError("Invalid retrieval trace")
        try:
            decisions = tuple(PackingDecision(**row) for row in data["decisions"])
            return cls(**dict(data, decisions=decisions))
        except TypeError as exc:
            raise ValueError("Invalid retrieval trace fields") from exc
