"""Execute validated actions against a fixture or a searchable corpus."""

from collections.abc import Callable, Mapping
from dataclasses import replace

from symposion.agent.actions import Answer, Read, Search
from symposion.agent.state import Observation, SearchObservation, State
from symposion.knowledge.corpus import Corpus
from symposion.knowledge.retrieval import WORD


def query_key(query: str):
    return frozenset(WORD.findall(query.lower()))


def run(question: str, decide: Callable[[State], Search | Read | Answer],
        corpus: Mapping[str, str] | Corpus, max_steps: int = 3) -> tuple[State, Answer]:
    """Each decision, including the final answer, consumes one step."""
    state = State(question)
    for _ in range(max_steps):
        action = decide(state)
        match action:
            case Search(query) if isinstance(corpus, Corpus):
                terms = query_key(query)
                if not terms:
                    raise ValueError("Search requires English keywords")
                if any(query_key(item.query) == terms for item in state.searches):
                    raise ValueError("Repeated search")
                result = SearchObservation(query, tuple(corpus.search(query)))
                state = replace(state, searches=(*state.searches, result))
            case Read(key):
                if isinstance(corpus, Corpus):
                    if key not in state.unread_ids:
                        raise ValueError(f"Not an unread search result: {key}")
                    text = corpus.read(key).text
                else:
                    if key not in corpus:
                        raise ValueError(f"Unknown passage: {key}")
                    text = corpus[key]
                state = replace(state, observations=(*state.observations, Observation(key, text)))
            case Answer(citations=keys):
                if not keys or len(set(keys)) != len(keys):
                    raise ValueError("Expected distinct, nonempty citations")
                for key in keys:
                    if key not in state.read_ids:
                        raise ValueError(f"Unread citation: {key}")
                return state, action
            case _:
                raise TypeError("Unsupported action")
    raise RuntimeError("Decision budget exhausted")
