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
from symposion.mas.beliefs import Revision, propose_revision
from symposion.mas.acts import ActDecision, select_act
from symposion.mas.understanding import PeerReading, read_peer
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
    reading: PeerReading | None = None
    decision: ActDecision | None = None
    revision: Revision | None = None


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


def run_stage(agent, actions, question, stage, *, trace=False, script=None, inbox=(),
              peer_understanding=False, dialogue_acts=False, beliefs=None):
    """Reuse private history while measuring only the current contribution."""
    key = agent.profile.agent_id
    meter = Meter(agent.model, agent_id=key, stage=stage)
    actions.clear()
    print(f"{stage.title()} | {key}")
    start = monotonic()
    answer = error = None
    revision = revision_meter = None
    corrections = []
    reading = reading_meter = decision = act_meter = None
    try:
        if peer_understanding and inbox:
            reading_meter = Meter(meter, agent_id=key, stage="peer_understanding")
            reading = read_peer(reading_meter, key, question, inbox[-1],
                                trace=trace, scripted=script is not None)
            if dialogue_acts:
                if beliefs is not None:
                    revision_meter = Meter(meter, agent_id=key, stage="belief_revision")
                    revision = propose_revision(
                        revision_meter, agent.profile, question, reading, inbox[-1], beliefs,
                        trace=trace, scripted=script is not None)
                act_meter = Meter(meter, agent_id=key, stage="dialogue_act")
                decision = select_act(act_meter, agent.profile, question, reading, inbox[-1],
                                      agent.session.turns[-1].answer.argument, revision=revision,
                                      trace=trace, scripted=script is not None)
        answer = agent.session.ask(question, agent.corpus, meter, trace=trace, script=script,
                                   task_intent=TaskIntent("discuss", "corpus", "none"), inbox=inbox,
                                   on_correction=corrections.append, reading=reading,
                                   decision=decision, revision=revision)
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
    if reading_meter is not None:
        metrics["peer_understanding"] = dict(reading_meter.report(), valid=reading is not None)
    if act_meter is not None:
        metrics["dialogue_act"] = dict(act_meter.report(), valid=decision is not None)
    if revision_meter is not None:
        metrics["belief_revision"] = dict(revision_meter.report(), valid=revision is not None)
    return StageResult(key, answer, error, metrics, reading, decision, revision)


def run_independent(question, participants, client, *, trace=False, script=None):
    """Run one independent opening per participant."""
    agents = prepare_agents(question, participants, client)
    return tuple(run_stage(agent, actions, question, "opening", trace=trace, script=script)
                 for agent, actions in agents)
