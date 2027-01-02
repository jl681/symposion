"""Tool contracts and registration rules shared across capabilities."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass

from symposion.agent.state import State
from symposion.domain.turn import Answer
from symposion.knowledge.corpus import Corpus
from symposion.models.tool_schema import tool


@dataclass(frozen=True)
class ToolContext:
    corpus: Corpus | Mapping[str, str]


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

    def schema(self, state: State) -> dict:
        """Build the strict model-facing schema for this decision."""
        return tool(self.name, self.description, self.properties(state))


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

    def __init__(self, message, *, repair=None, position=None):
        super().__init__(message)
        # The validator selects the repair field and optional one-based position.
        self.repair = repair
        self.position = position
