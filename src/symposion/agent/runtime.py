"""Execute validated actions against supplied passages or a searchable corpus."""

from collections.abc import Callable, Mapping
from dataclasses import replace

from symposion.domain.turn import Answer
from symposion.agent.execution import available_actions, plan
from symposion.agent.state import Observation, State
from symposion.agent.intent import TaskIntent
from symposion.agent.tools import DEFAULT_TOOLS, InvalidRetrieval, ToolContext
from symposion.knowledge.corpus import Corpus


def _can_finish(state, code, registry, allowed):
    """Only an already available, evidence-backed answer can end a stalled search."""
    answer = registry.named("answer")
    return (code in ("repeated_search", "repeated_read") and bool(state.observations)
            and all(item.text.strip() for item in state.observations)
            and answer is not None and answer.terminal and answer.corpus_tool
            and answer.action in allowed)


def run(question: str, decide: Callable[[State], object],
        corpus: Mapping[str, str] | Corpus, max_steps: int = 3, *,
        agentic=False, registry=DEFAULT_TOOLS, on_rejection=None, task_intent: TaskIntent | None = None,
        fixed_passage_ids=(), finish_on_repeat=False) -> tuple[State, Answer]:
    """Validate the whole decision, execute sequentially, then merge state updates."""
    observations = tuple(Observation(key, corpus.read(key).text if isinstance(corpus, Corpus) else corpus[key])
                         for key in fixed_passage_ids)
    state = State(question, task_intent=task_intent, observations=observations)
    replanned = False
    finishing = False
    while state.step <= max_steps:
        remaining = max_steps - state.step + 1
        allowed = None
        if agentic:
            allowed = available_actions(state, remaining, registry)
            if not allowed:
                raise RuntimeError("Insufficient steps to obtain corpus evidence")
        decision = decide(state)
        if finishing and type(decision) is not registry.named("answer").action:
            raise ValueError("Expected only answer after retrieval recovery")
        try:
            calls = plan(decision, registry, state, remaining, allowed)
            context = ToolContext(corpus)
            for spec, action in calls:
                spec.validate(state, action, context)
        except InvalidRetrieval as exc:
            if not agentic or on_rejection is None or finishing:
                raise
            finishing = (replanned and finish_on_repeat and not fixed_passage_ids
                         and _can_finish(state, exc.code, registry, allowed))
            on_rejection(dict(step=state.step, code=exc.code, guidance=exc.guidance,
                              passage_id=exc.passage_id, read_ids=sorted(state.read_ids),
                              unread_ids=sorted(state.unread_ids), retry=not replanned, finish=finishing))
            if replanned and not finishing:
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
