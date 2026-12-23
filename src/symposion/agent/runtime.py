"""Execute validated actions against a fixture or a searchable corpus."""

from collections.abc import Callable, Mapping
from dataclasses import replace

from symposion.agent.actions import Answer, AnswerFromMemory, RecallMemory
from symposion.agent.execution import available_actions, plan
from symposion.agent.structured_memory import Memory
from symposion.agent.state import Observation, State
from symposion.agent.intent import TaskIntent
from symposion.agent.tool_registry import DEFAULT_TOOLS, InvalidRetrieval, ToolContext
from symposion.knowledge.corpus import Corpus


def run(question: str, decide: Callable[[State], object],
        corpus: Mapping[str, str] | Corpus, max_steps: int = 3, *,
        agentic=False, recall: Callable[[RecallMemory], tuple[Memory, ...]] | None = None,
        registry=DEFAULT_TOOLS, on_rejection=None, task_intent: TaskIntent | None = None,
        fixed_passage_ids=()) -> tuple[State, Answer]:
    """Validate the whole decision, execute sequentially, then merge state updates."""
    observations = tuple(Observation(key, corpus.read(key).text if isinstance(corpus, Corpus) else corpus[key])
                         for key in fixed_passage_ids)
    state = State(question, task_intent=task_intent, observations=observations)
    replanned = False
    while state.step <= max_steps:
        remaining = max_steps - state.step + 1
        allowed = None
        if agentic:
            allowed = available_actions(state, remaining, recall is not None, registry)
            if not allowed:
                raise RuntimeError("Insufficient steps to obtain corpus evidence")
        decision = decide(state)
        try:
            calls = plan(decision, registry, state, remaining, allowed)
            context = ToolContext(corpus, recall, any(spec.corpus_tool for spec, _ in calls))
            for spec, action in calls:
                if not agentic and spec.action in (RecallMemory, AnswerFromMemory):
                    raise ValueError(f"Unavailable action: {spec.name}")
                spec.validate(state, action, context)
        except InvalidRetrieval as exc:
            if not agentic or on_rejection is None:
                raise
            on_rejection(dict(step=state.step, code=exc.code, guidance=exc.guidance,
                              passage_id=exc.passage_id, read_ids=sorted(state.read_ids),
                              unread_ids=sorted(state.unread_ids), retry=not replanned))
            if replanned:
                raise
            replanned = True
            continue
        updates = {}
        for spec, action in calls:
            result = spec.handler(state, action, context)
            if spec.terminal:
                if not isinstance(result, Answer):
                    raise TypeError(f"Expected an Answer from {spec.name}")
                return state, result
            if not isinstance(result, dict) or not result.keys() <= spec.writes:
                raise ValueError(f"Undeclared state update from {spec.name}")
            updates.update(result)
        state = replace(state, step=state.step + len(calls), **updates)
    raise RuntimeError("Decision budget exhausted")
