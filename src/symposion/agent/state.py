from dataclasses import dataclass, field

from symposion.agent.actions import RecallMemory
from symposion.agent.structured_memory import Memory
from symposion.knowledge.retrieval import SearchResult


@dataclass(frozen=True)
class SearchObservation:
    query: str
    results: tuple[SearchResult, ...]


@dataclass(frozen=True)
class Observation:
    passage_id: str
    text: str


@dataclass(frozen=True)
class State:
    question: str
    observations: tuple[Observation, ...] = ()
    searches: tuple[SearchObservation, ...] = ()
    recall_intent: RecallMemory | None = None
    recalled: tuple[Memory, ...] = ()
    tool_results: dict = field(default_factory=dict)
    step: int = 1

    @property
    def read_ids(self):
        return {item.passage_id for item in self.observations}

    @property
    def unread_ids(self):
        return {hit.id for search in self.searches for hit in search.results} - self.read_ids
