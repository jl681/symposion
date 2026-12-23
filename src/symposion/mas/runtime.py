"""Schedule synchronous debate rounds over private philosopher sessions."""

from dataclasses import dataclass, replace
from http.client import HTTPException
from time import monotonic

from symposion.agent.actions import Answer, StructuredAnswer
from symposion.agent.intent import TaskIntent
from symposion.agent.philosopher import PhilosopherAgent
from symposion.agent.profile import AgentProfile
from symposion.agent.tool_registry import ToolRegistry, tools_for
from symposion.agent.turn import Turn
from symposion.instrumentation import Meter
from symposion.mas.context import AgentContext
from symposion.mas.messages import (
    AssignmentMessage, DebateMessage, MessageKind, build_inbox, validate_target_refs,
)
from symposion.mas.beliefs import Revision, propose_revision
from symposion.mas.acts import ActDecision, select_act
from symposion.mas.understanding import PeerReading, read_peer
from symposion.knowledge.corpus import Corpus


@dataclass(frozen=True)
class Participant:
    profile: AgentProfile
    corpus: Corpus
    fixed_opening: Turn | None = None


@dataclass(frozen=True)
class StageResult:
    agent_id: str
    answer: Answer | None
    error: str | None
    metrics: dict
    reading: PeerReading | None = None
    decision: ActDecision | None = None
    revision: Revision | None = None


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


def run_stage(agent, actions, context: AgentContext, *, trace=False, script=None,
              peer_understanding=False, dialogue_acts=False, beliefs=None):
    """Reuse private history while measuring only the current contribution."""
    key = agent.profile.agent_id
    question, stage = context.question, context.stage
    context.check(question, key)
    inbox = context.peers
    meter = Meter(agent.model, agent_id=key, stage=stage)
    actions.clear()
    print(f"{stage.title()} | {key}")
    start = monotonic()
    answer = error = None
    revision = revision_meter = None
    corrections = []
    reading = reading_meter = decision = act_meter = None
    try:
        if context.assignment and peer_understanding:
            raise ValueError("Peer understanding requires a peer message")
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
                                   task_intent=TaskIntent("discuss", "corpus", "none"), agent_context=context,
                                   on_correction=corrections.append, reading=reading,
                                   decision=decision, revision=revision)
    except (ValueError, RuntimeError, OSError, HTTPException) as exc:
        error = f"{type(exc).__name__}: {exc}"
    elapsed = round((monotonic() - start) * 1000, 2)
    metrics = dict(meter.report(), turn_ms=elapsed, actions=actions.copy())
    if context.fixed_passage_ids:
        metrics["fixed_passage_ids"] = list(context.fixed_passage_ids)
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


def _replay_opening(agent, turn):
    """Restore private history. The current topology publishes its own messages."""
    agent.session.turns.append(turn)
    key = agent.profile.agent_id
    meter = Meter(agent.model, agent_id=key, stage="opening")
    metrics = dict(meter.report(), replayed=True, turn_ms=0, actions=[], first_pass_valid=None,
                   correction_count=0, correction_reasons=[], recovered=None)
    return StageResult(key, turn.answer, None, metrics)


class RoutingError(ValueError):
    """A round could not be prepared before the first speaker ran."""


@dataclass(frozen=True)
class RoundResult:
    contexts: tuple[AgentContext, ...]
    results: tuple[StageResult, ...]
    messages: tuple[DebateMessage | None, ...]

    @property
    def complete(self):
        return all(r.answer is not None and r.error is None for r in self.results)


def _publication(context, result, recipient, structured):
    """Project a contribution onto its public fields, excluding private stage data."""
    answer = result.answer
    if answer is None or result.error or recipient is None:
        return None
    target = context.peers[-1] if context.peers else None
    if structured:
        if not isinstance(answer, StructuredAnswer):
            raise ValueError("Structured exchange requires a structured answer")
        if target:
            validate_target_refs(answer.target_refs, target)
        elif answer.target_refs:
            raise ValueError("An opening cannot target another message")
        body = answer.argument.render()
    else:
        body = "\n\n".join(filter(None, (answer.interpretation, answer.application, answer.clarification)))
    return DebateMessage(
        id=f"{context.round_id}-{context.agent_id}", round_id=context.round_id,
        sender_id=context.agent_id, kind=MessageKind(context.stage),
        recipient_ids=recipient if isinstance(recipient, tuple) else (recipient,),
        body=body, passage_ids=answer.citations, target_message_id=target.id if target else None,
        argument=answer.argument if structured else None,
        target_refs=answer.target_refs if structured else (),
        act=result.decision.act if result.decision else None,
    )


class OrchestrationRuntime:
    """One debate. The topology selects stages and recipients and decides when to stop."""

    def __init__(self, question, participants, client, *, topology, structured=False, trace=False):
        if topology not in ("independent", "decentralized", "centralized", "hybrid"):
            raise ValueError("Unknown debate topology")
        if topology in ("centralized", "hybrid") and not structured:
            raise ValueError("The chair requires structured arguments")
        participants = tuple(participants)
        self.agents = prepare_agents(question, participants, client, structured=structured)
        self.ids = tuple(agent.profile.agent_id for agent, _ in self.agents)
        self.fixed = {p.profile.agent_id: p.fixed_opening for p in participants if p.fixed_opening}
        if self.fixed:
            if not structured or self.fixed.keys() != set(self.ids):
                raise ValueError("Fixed openings require a full structured roster")
            for agent, _ in self.agents:
                turn = self.fixed[agent.profile.agent_id]
                if (turn.question != question or not isinstance(turn.answer, StructuredAnswer)
                        or turn.answer.target_refs or not turn.answer.citations):
                    raise ValueError("Invalid fixed opening")
                for key in turn.answer.citations:
                    agent.corpus.read(key)
        if "chair" in self.ids:
            raise ValueError("The chair ID is reserved")
        self.question = question
        self.topology = topology
        self.structured = structured
        self.trace = trace
        self.completed = ()
        self.next_round = 1
        self.failed = False

    def _check_routes(self, recipients, assignments):
        if self.topology == "hybrid" and self.next_round == 2 and not assignments:
            raise RoutingError("Hybrid requires chair assignments")
        if assignments:
            if (self.topology not in ("centralized", "hybrid") or len(assignments) != len(self.ids)
                    or not all(isinstance(m, AssignmentMessage) for m in assignments)):
                raise RoutingError("Expected one chair assignment per speaker")
        if recipients is None:
            return
        if set(recipients) != set(self.ids):
            raise RoutingError("Expected a destination for each speaker")
        for sender, dest in recipients.items():
            if self.topology == "decentralized" and dest in self.ids and dest != sender:
                continue
            if self.topology == "centralized" and dest == "chair" and self.next_round == 1:
                continue
            if (self.topology == "hybrid" and self.next_round == 1 and len(self.ids) == 2
                    and isinstance(dest, tuple) and len(dest) == 2
                    and set(dest) == {"chair", *self.ids} - {sender}):
                continue
            raise RoutingError("Invalid message destination for this topology")

    def run_round(self, stage, *, recipients=None, assignments=(), script_for=None, controlled=False,
                  peer_understanding=False, dialogue_acts=False, beliefs=None):
        if self.failed:
            raise RuntimeError("Cannot advance after an incomplete round")
        if self.fixed and self.next_round > 2:
            raise RuntimeError("Fixed openings support two rounds only")
        recipients = dict(recipients) if recipients is not None else None
        if stage == "self_critique" and (self.topology != "independent" or not self.structured):
            raise RoutingError("Self-critique requires independent structured openings")
        assignments = tuple(assignments)
        self._check_routes(recipients, assignments)
        snapshot = self.completed + assignments
        try:
            contexts = tuple(
                AgentContext(self.question, key, self.next_round, stage,
                             build_inbox(key, snapshot, round_id=self.next_round, topology=self.topology)
                             if snapshot else (),
                             fixed_passage_ids=self.fixed[key].answer.citations
                             if self.fixed and self.next_round == 2 else (), controlled=controlled)
                for key in self.ids
            )
            if assignments and any(not ctx.assignment or bool(ctx.peers) != (self.topology == "hybrid")
                                   for ctx in contexts):
                raise ValueError("Incomplete chaired delivery")
        except ValueError as exc:
            raise RoutingError(str(exc)) from exc

        # All speakers see the same snapshot, even when executed sequentially.
        # Once execution starts, private sessions may change. Only a complete batch can advance.
        self.failed = True
        if self.fixed and self.next_round == 1:
            results = tuple(_replay_opening(agent, self.fixed[agent.profile.agent_id])
                            for agent, _ in self.agents)
        else:
            results = tuple(
                run_stage(agent, actions, context, trace=self.trace,
                          script=script_for(context) if script_for else None,
                          peer_understanding=peer_understanding, dialogue_acts=dialogue_acts,
                          beliefs=beliefs.get(context.agent_id) if beliefs else None)
                for (agent, actions), context in zip(self.agents, contexts)
            )
        messages = tuple(
            _publication(context, result, recipients[context.agent_id] if recipients else None,
                         self.structured)
            for context, result in zip(contexts, results)
        )
        batch = RoundResult(contexts, results, messages)
        if batch.complete:
            self.completed += tuple(m for m in messages if m is not None)
            self.next_round += 1
            self.failed = False
        return batch
