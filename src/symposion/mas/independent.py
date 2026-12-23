"""Collect independent, text-grounded openings without sharing conversation state."""

from dataclasses import dataclass, replace
from http.client import HTTPException
from time import monotonic

from symposion.agent.actions import Answer, StructuredAnswer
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
class StageResult:
    agent_id: str
    answer: Answer | None
    error: str | None
    metrics: dict


Opening = StageResult


def _record(spec, actions):
    """Record executed handlers, including individual actions within a batch."""
    def handler(state, action, context):
        actions.append(spec.name)
        return spec.handler(state, action, context)

    return replace(spec, handler=handler)


def prepare_agents(question, participants, client, *, structured=False):
    """Validate the roster and create a private session for each author."""
    if not question.strip():
        raise ValueError("Expected a nonempty question")
    participants = tuple(participants)
    ids = [p.profile.agent_id for p in participants]
    if len(ids) < 2 or len(ids) != len(set(ids)):
        raise ValueError("Expected at least two distinct agents")

    agents = []
    for participant in participants:
        profile = participant.profile
        actions = []
        registry = ToolRegistry(_record(spec, actions) for spec in tools_for(profile, structured=structured)
                                if spec.corpus_tool)
        agent = PhilosopherAgent(profile, participant.corpus, client, registry=registry)
        agents.append((agent, actions))

    return agents


def run_stage(agent, actions, question, stage, *, trace=False, script=None, inbox=()):
    """Reuse private history while measuring only the current contribution."""
    key = agent.profile.agent_id
    meter = Meter(agent.model, agent_id=key, stage=stage)
    actions.clear()
    print(f"{stage.title()} | {key}")
    start = monotonic()
    answer = error = None
    corrections = []
    try:
        answer = agent.session.ask(question, agent.corpus, meter, trace=trace, script=script,
                                   task_intent=TaskIntent("discuss", "corpus", "none"), inbox=inbox,
                                   on_correction=corrections.append)
    except (ValueError, RuntimeError, OSError, HTTPException) as exc:
        error = f"{type(exc).__name__}: {exc}"
    elapsed = round((monotonic() - start) * 1000, 2)
    metrics = dict(meter.report(), turn_ms=elapsed, actions=actions.copy())
    if agent.session.registry.named("answer").action is StructuredAnswer:
        accepted = isinstance(answer, StructuredAnswer)
        attempted = script is None and (accepted or bool(corrections))
        metrics.update(
            first_pass_valid=not corrections if attempted else None,
            correction_count=len(corrections),
            correction_reasons=corrections,
            recovered=accepted if corrections else None,
        )
    return StageResult(key, answer, error, metrics)


def run_independent(question, participants, client, *, trace=False, script=None):
    """Run one independent opening per participant."""
    agents = prepare_agents(question, participants, client)
    return tuple(run_stage(agent, actions, question, "opening", trace=trace, script=script)
                 for agent, actions in agents)
