"""Discover candidate passages without making them citable."""

from symposion.agent.actions import Search
from symposion.agent.state import SearchObservation
from symposion.knowledge.corpus import Corpus
from symposion.knowledge.retrieval import WORD

from .registry import InvalidRetrieval, ToolSpec


def _properties(state):
    return {
        "query": {"type": "string"},
    }


def _query_key(query):
    return frozenset(WORD.findall(query.lower()))


def _validate(state, action, context):
    if not isinstance(context.corpus, Corpus):
        raise ValueError("Search requires a searchable corpus")
    terms = _query_key(action.query)
    if not terms:
        raise InvalidRetrieval("invalid_query", "Search requires English keywords.")
    if any(_query_key(item.query) == terms for item in state.searches):
        raise InvalidRetrieval("repeated_search", "Repeated search. Change keywords or use existing results.")


def _execute(state, action, context):
    result = SearchObservation(action.query, tuple(context.corpus.search(action.query)))
    return dict(searches=(*state.searches, result))


SEARCH = ToolSpec(
    "search", Search, "Find candidate passages using English keywords.",
    _properties, _execute, writes=frozenset({"searches"}),
    read_only=True, batch_safe=True, corpus_tool=True, validate=_validate,
    reserve=lambda state: 1 if state.read_ids else 2,
)
