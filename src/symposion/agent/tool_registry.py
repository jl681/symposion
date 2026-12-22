"""Tool definitions shared by the dialogue schema, parser and runtime."""

from collections.abc import Callable, Mapping
from functools import partial
from dataclasses import dataclass, replace

from symposion.agent.actions import (
    EVIDENCE_SCOPES, RECALL_KINDS, TEMPORAL_INTENTS,
    Answer, AnswerFromMemory, Read, RecallMemory, Search,
)
from symposion.agent.profile import MILL_PROFILE
from symposion.agent.state import Observation, SearchObservation, State
from symposion.knowledge.corpus import Corpus
from symposion.knowledge.retrieval import WORD


@dataclass(frozen=True)
class ToolContext:
    corpus: Corpus | Mapping[str, str]
    recall: Callable | None
    corpus_requested: bool


@dataclass(frozen=True)
class ToolSpec:
    """read_only describes external effects. writes lists allowed State updates."""

    name: str
    action: type
    description: str
    properties: Callable[[State], dict]
    handler: Callable[[State, object, ToolContext], dict | Answer]
    requires: frozenset[str] = frozenset()
    writes: frozenset[str] = frozenset()
    read_only: bool = False
    batch_safe: bool = False
    terminal: bool = False
    corpus_tool: bool = False
    reserve: Callable[[State], int] = lambda state: 1
    validate: Callable = lambda state, action, context: None
    decode: Callable[[dict, bool], object] | None = None
    diagnose_unavailable: Callable | None = None


class ToolRegistry:
    def __init__(self, specs=()):
        self._names = {}
        self._actions = {}
        for spec in specs:
            self.register(spec)

    def register(self, spec: ToolSpec):
        if not spec.name or not isinstance(spec.action, type):
            raise ValueError("Expected a tool name and action type")
        if spec.name in self._names or spec.action in self._actions:
            raise ValueError(f"Duplicate tool name or action: {spec.name}")
        if spec.batch_safe and not spec.read_only:
            raise ValueError("Only read-only tools may opt into batching")
        if spec.terminal and (spec.writes or spec.batch_safe):
            raise ValueError("Terminal tools must run alone without state updates")
        if not spec.writes <= (State.__dataclass_fields__.keys() - {"question", "step", "task_intent"}):
            raise ValueError("Unknown or protected state field")
        self._names[spec.name] = self._actions[spec.action] = spec

    def __iter__(self):
        return iter(self._names.values())

    def named(self, name):
        return self._names.get(name)

    def for_action(self, action):
        try:
            return self._actions[type(action)]
        except KeyError as exc:
            raise ValueError(f"Unregistered action: {type(action).__name__}") from exc


class InvalidRetrieval(ValueError):
    """A rejected retrieval proposal. Only trusted guidance goes into the prompt."""

    def __init__(self, code, guidance, passage_id=None):
        self.code = code
        self.guidance = guidance
        self.passage_id = passage_id
        super().__init__(f"{code}: {guidance}")


class InvalidAnswer(ValueError):
    """A final answer has malformed arguments that the model can correct."""


def _decode_answer(args, retrieval):
    keys = args.pop("citations", None) if retrieval else [args.pop("citation", None)]
    for field in ("interpretation", "clarification", "application"):
        value = args.get(field)
        if not isinstance(value, str):
            raise InvalidAnswer(f"Expected a string for answer.{field}")
        if not value.strip() and (field == "interpretation" or not retrieval):
            raise InvalidAnswer(f"Expected nonempty answer.{field}")
        args[field] = value.strip()
    if not isinstance(keys, list) or not keys or not all(
        isinstance(key, str) and key.strip() for key in keys
    ):
        raise InvalidAnswer("Missing or invalid answer citations")
    if set(args) != {"interpretation", "clarification", "application"}:
        raise InvalidAnswer("Unexpected answer fields")
    return Answer(citations=tuple(keys), **args)


def _check_subject(action, profile):
    if action.subject not in ("any", *profile.subjects):
        raise ValueError("Invalid recall subject")


def _decode_recall(args, retrieval, *, profile=MILL_PROFILE):
    action = RecallMemory(**args)
    _check_subject(action, profile)
    return action


def _validate_recall(state, action, context, *, profile=MILL_PROFILE):
    _check_subject(action, profile)


def _query_key(query):
    return frozenset(WORD.findall(query.lower()))


def _validate_search(state, action, context):
    if not isinstance(context.corpus, Corpus):
        raise ValueError("Search requires a searchable corpus")
    terms = _query_key(action.query)
    if not terms:
        raise InvalidRetrieval("invalid_query", "Search requires English keywords.")
    if any(_query_key(item.query) == terms for item in state.searches):
        raise InvalidRetrieval("repeated_search", "Repeated search. Change keywords or use existing results.")


def _search(state, action, context):
    result = SearchObservation(action.query, tuple(context.corpus.search(action.query)))
    return dict(searches=(*state.searches, result))


def _validate_read_id(state, key):
    if key in state.read_ids:
        raise InvalidRetrieval("repeated_read", "Already read. Use the existing observation.", key)
    if key not in state.unread_ids:
        raise InvalidRetrieval("undiscovered_read", "Unavailable passage outside search results. "
                               "Only read IDs offered by the current read tool.", key)


def _unavailable_read(state, action):
    _validate_read_id(state, action.passage_id)
    raise InvalidRetrieval("unavailable_read", "Unavailable action: Read. Choose an offered tool.",
                           action.passage_id)


def _validate_read(state, action, context):
    key = action.passage_id
    if isinstance(context.corpus, Corpus):
        _validate_read_id(state, key)
    elif key not in context.corpus:
        raise ValueError(f"Unknown passage: {key}")


def _read(state, action, context):
    key = action.passage_id
    corpus = context.corpus
    text = corpus.read(key).text if isinstance(corpus, Corpus) else corpus[key]
    return dict(observations=(*state.observations, Observation(key, text)))


def _recall(state, action, context):
    if context.corpus_requested:
        action = replace(action, evidence_scope="hybrid")
    return dict(recall_intent=action, recalled=context.recall(action))


def _answer(state, action, context):
    keys = action.citations
    if not keys or len(set(keys)) != len(keys):
        raise ValueError("Expected distinct, nonempty citations")
    for key in keys:
        if key not in state.read_ids:
            raise ValueError(f"Unread citation: {key}")
    return action


def _conversation(state, action, context):
    if not action.text.strip():
        raise ValueError("Empty conversation answer")
    return Answer("", "", action.text, ())


def _recall_reserve(state):
    if state.read_ids or not state.searches:
        return 1
    return 2 if state.unread_ids else 3


def _search_properties(state):
    return {
        "query": {"type": "string"},
    }


def _read_properties(state):
    return {
        "passage_id": {"type": "string", "enum": sorted(state.unread_ids)},
    }


def _answer_properties(state):
    return {
        "clarification": {"type": "string"},
        "interpretation": {"type": "string"},
        "application": {"type": "string"},
        "citations": {"type": "array", "items": {
            "type": "string", "enum": sorted(state.read_ids),
        }},
    }


def _recall_memory_properties(state, *, profile=MILL_PROFILE):
    return {
        "query": {"type": "string", "description": "Semantic topic shared by the requested memories."},
        "evidence_scope": {"type": "string", "enum": list(EVIDENCE_SCOPES),
                           "description": "Use dialogue for what was said, including personal views "
                                          "on any topic. Use hybrid only if the question also needs "
                                          f"{profile.name}'s writings, e.g. comparing views with {profile.name}."},
        "subject": {"type": "string", "enum": ["any", *profile.subjects],
                    "description": "Whose view, not who spoke. Use user for my views, "
                                   f"{profile.assistant_id} for the assistant, any if unclear."},
        "temporal_intent": {"type": "string", "enum": list(TEMPORAL_INTENTS),
                            "description": "earliest for original, latest for current, evolution "
                                           "for changes or before/after, relevant otherwise."},
        "kind": {"type": "string", "enum": list(RECALL_KINDS),
                 "description": "Restrict only for an explicit memory type. Prefer any for broad views."},
        "required_term": {"type": "string", "description": "Literal topic required in each quote "
                          "for a specific term, e.g. 遗产税. Otherwise use an empty string, "
                          "especially for paraphrases and changes of view."},
    }


def _answer_from_memory_properties(state):
    return {
        "text": {"type": "string"},
    }


DEFAULT_TOOLS = ToolRegistry([
    ToolSpec("search", Search, "Find candidate passages using English keywords.",
             _search_properties, _search, writes=frozenset({"searches"}),
             read_only=True, batch_safe=True, corpus_tool=True, validate=_validate_search,
             reserve=lambda state: 1 if state.read_ids else 2),
    ToolSpec("read", Read, "Read a previously discovered passage.",
             _read_properties, _read, requires=frozenset({"unread"}),
             writes=frozenset({"observations"}), read_only=True, batch_safe=True, corpus_tool=True,
             validate=_validate_read, diagnose_unavailable=_unavailable_read),
    ToolSpec("answer", Answer, "Provide a nonempty interpretation supported by read passages. "
             "Use an empty string for clarification or application when unnecessary.",
             _answer_properties, _answer, requires=frozenset({"evidence"}),
             terminal=True, corpus_tool=True, decode=_decode_answer),
    ToolSpec("recall_memory", RecallMemory, "Search older turns once. Use one call for both endpoints.",
             _recall_memory_properties, _recall, requires=frozenset({"memory"}),
             writes=frozenset({"recall_intent", "recalled"}), read_only=True, batch_safe=True,
             reserve=_recall_reserve, decode=_decode_recall, validate=_validate_recall),
    ToolSpec("answer_from_memory", AnswerFromMemory,
             "Answer about dialogue only, or state missing evidence.",
             _answer_from_memory_properties, _conversation, requires=frozenset({"dialogue"}),
             terminal=True),
])

def tools_for(profile, registry=DEFAULT_TOOLS):
    """Copy tool definitions and bind recall vocabulary to the selected identity."""
    specs = []
    for spec in registry:
        if spec.action is RecallMemory:
            spec = replace(spec, properties=partial(_recall_memory_properties, profile=profile),
                           decode=partial(_decode_recall, profile=profile),
                           validate=partial(_validate_recall, profile=profile))
        specs.append(spec)
    return ToolRegistry(specs)
