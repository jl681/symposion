"""Collect independent, text-grounded openings without sharing conversation state."""

from dataclasses import dataclass, replace
from http.client import HTTPException
from time import monotonic

from symposion.agent.actions import Answer
from symposion.agent.intent import TaskIntent
from symposion.agent.philosopher import PhilosopherAgent
from symposion.agent.profile import AgentProfile
from symposion.agent.tool_registry import ToolRegistry, tools_for
from symposion.instrumentation import Meter
from symposion.knowledge.corpus import Corpus


@dataclass(frozen=True)
class Participant:
    profile: AgentProfile
    corpus: Corpus


@dataclass(frozen=True)
class Opening:
    agent_id: str
    answer: Answer | None
    error: str | None
    metrics: dict


def _record(spec, actions):
    """Record executed handlers, including individual actions within a batch."""
    def handler(state, action, context):
        actions.append(spec.name)
        return spec.handler(state, action, context)

    return replace(spec, handler=handler)


def run_independent(question, participants, client, *, trace=False, script=None):
    """Preflight the roster, then run one fresh session per author in roster order."""
    if not question.strip():
        raise ValueError("Expected a nonempty question")
    participants = tuple(participants)
    ids = [p.profile.agent_id for p in participants]
    if len(ids) < 2 or len(ids) != len(set(ids)):
        raise ValueError("Expected at least two distinct agents")

    agents = []
    for participant in participants:
        profile = participant.profile
        meter = Meter(client, agent_id=profile.agent_id, stage="opening")
        actions = []
        registry = ToolRegistry(_record(spec, actions) for spec in tools_for(profile)
                                if spec.corpus_tool)
        agent = PhilosopherAgent(profile, participant.corpus, meter, registry=registry)
        agents.append((agent, meter, actions))

    results = []
    for agent, meter, actions in agents:
        key = agent.profile.agent_id
        print(f"Opening | {key}")
        start = monotonic()
        answer = error = None
        try:
            answer = agent.ask(question, trace=trace, script=script,
                               task_intent=TaskIntent("discuss", "corpus", "none"))
        except (ValueError, RuntimeError, OSError, HTTPException) as exc:
            error = f"{type(exc).__name__}: {exc}"
        elapsed = round((monotonic() - start) * 1000, 2)
        metrics = dict(meter.report(), turn_ms=elapsed, actions=actions)
        results.append(Opening(key, answer, error, metrics))
    return tuple(results)
