"""Read a discovered passage, or look up an ID in the single-passage policy."""

from symposion.agent.actions import Read
from symposion.agent.state import Observation
from symposion.knowledge.corpus import Corpus
from symposion.models.tool_schema import tool

from .registry import InvalidRetrieval, ToolSpec


def _passage_properties(ids):
    return {"passage_id": {"type": "string", "enum": list(ids)}}


def single_passage_read(passage_ids):
    return tool("read", "Look up a passage by ID.", _passage_properties(passage_ids))


def _validate_read_id(state, key):
    if key in state.read_ids:
        raise InvalidRetrieval("repeated_read", "Already read. Use the existing observation.", key)
    if key not in state.unread_ids:
        raise InvalidRetrieval("undiscovered_read", "Unavailable passage outside search results. "
                               "Only read IDs offered by the current read tool.", key)


def _unavailable(state, action):
    _validate_read_id(state, action.passage_id)
    raise InvalidRetrieval("unavailable_read", "Unavailable action: Read. Choose an offered tool.",
                           action.passage_id)


def _validate(state, action, context):
    key = action.passage_id
    if isinstance(context.corpus, Corpus):
        _validate_read_id(state, key)
    elif key not in context.corpus:
        raise ValueError(f"Unknown passage: {key}")


def _execute(state, action, context):
    key = action.passage_id
    corpus = context.corpus
    text = corpus.read(key).text if isinstance(corpus, Corpus) else corpus[key]
    return dict(observations=(*state.observations, Observation(key, text)))


READ = ToolSpec(
    "read", Read, "Read a previously discovered passage.",
    lambda state: _passage_properties(sorted(state.unread_ids)), _execute,
    requires=frozenset({"unread"}), writes=frozenset({"observations"}),
    read_only=True, batch_safe=True, corpus_tool=True,
    validate=_validate, diagnose_unavailable=_unavailable,
)
