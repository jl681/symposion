"""Execute validated actions against a fixture or a searchable corpus."""

from collections.abc import Callable, Mapping
from dataclasses import replace

from symposion.agent.actions import Answer, AnswerFromMemory, Read, RecallMemory, Search
from symposion.agent.structured_memory import Memory
from symposion.agent.state import Observation, SearchObservation, State
from symposion.knowledge.corpus import Corpus
from symposion.knowledge.retrieval import WORD


def query_key(query: str):
    return frozenset(WORD.findall(query.lower()))


def available_actions(state: State, remaining: int, can_recall: bool) -> set[type]:
    """Reserve enough steps to read and cite once corpus work begins."""
    allowed = set()
    if not state.searches and not state.read_ids:
        if state.recall_intent and state.recall_intent.evidence_scope == "dialogue":
            return {AnswerFromMemory}
        allowed.add(AnswerFromMemory)
    if state.read_ids:
        allowed.add(Answer)
    if remaining >= 2 and state.unread_ids:
        allowed.add(Read)
    if remaining >= (2 if state.read_ids else 3):
        allowed.add(Search)
    if can_recall and state.recall_intent is None:
        if AnswerFromMemory in allowed or Answer in allowed:
            needed = 1
        else:
            needed = 2 if state.unread_ids else 3
        if remaining > needed:
            allowed.add(RecallMemory)
    return allowed


def run(question: str, decide: Callable[[State], Search | Read | Answer | RecallMemory | AnswerFromMemory],
        corpus: Mapping[str, str] | Corpus, max_steps: int = 3, *,
        agentic=False, recall: Callable[[RecallMemory], tuple[Memory, ...]] | None = None) -> tuple[State, Answer]:
    """Each decision, including the final answer, consumes one step."""
    state = State(question)
    for _ in range(max_steps):
        if agentic:
            allowed = available_actions(state, max_steps - state.step + 1, recall is not None)
            if not allowed:
                raise RuntimeError("Insufficient steps to obtain corpus evidence")
        action = decide(state)
        if agentic and type(action) not in allowed:
            raise ValueError(f"Unavailable action: {type(action).__name__}")
        match action:
            case RecallMemory() if agentic and recall is not None:
                state = replace(state, recall_intent=action, recalled=recall(action))
            case AnswerFromMemory(text) if agentic:
                if not text.strip():
                    raise ValueError("Empty conversation answer")
                return state, Answer("", "", text, ())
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
