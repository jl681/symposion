"""Schedule synchronous debate rounds over private philosopher sessions."""

from dataclasses import dataclass, field, replace
from functools import partial
from http.client import HTTPException
import sys
from time import monotonic
from uuid import uuid4

from symposion.agent.actions import Answer, StructuredAnswer
from symposion.agent.intent import TaskIntent
from symposion.agent.philosopher import PhilosopherAgent
from symposion.domain.profile import AgentProfile
from symposion.agent.tools import ToolRegistry, tools_for
from symposion.domain.turn import Turn
from symposion.instrumentation import Meter
from symposion.mas.communication.context import AgentContext
from symposion.mas.communication.messages import (
    AssignmentMessage, DebateMessage, MessageKind, validate_questions, validate_response_act, validate_target_refs,
)
from symposion.mas.deliberation.acts import ActDecision, DialogueAct, select_act
from symposion.mas.deliberation.beliefs import Belief, Revision, initialize, propose_revision
from symposion.mas.deliberation.targets import TargetCandidate, TargetSelection, select_target, target_candidates
from symposion.mas.deliberation.termination import RoundDecision
from symposion.mas.deliberation.understanding import PeerReading, read_peer
from symposion.mas.events import EventSink, RuntimeEvents
from symposion.mas.failure_reason import public_failure_reason
from symposion.mas.memory.belief_versions import BeliefVersion
from symposion.mas.memory.context_budget import (
    AnswerView, ContextBudget, memory_options, pack_memory,
)
from symposion.mas.memory.discussion import DiscussionState, discussion_state
from symposion.mas.memory.ownership import MemoryAccess
from symposion.mas.memory.private import extract_private_memories
from symposion.mas.memory.questions import QuestionThread, question_threads
from symposion.mas.memory.records import MemoryRecord
from symposion.mas.memory.retrieval import (
    RetrievalScope, build_scope, current_private, visible_private, visible_shared,
)
from symposion.mas.memory.retrieval_trace import PackingDecision, RetrievalTrace
from symposion.mas.memory.shared import extract_shared_memories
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


def _record(spec, actions, events, agent_id):
    """Record executed handlers, including individual actions within a batch."""
    def handler(state, action, context):
        actions.append(spec.name)
        if events is None:
            return spec.handler(state, action, context)
        fields = dict(agent_id=agent_id, tool=spec.name, step=len(actions))
        events.emit("tool.started", **fields)
        try:
            result = spec.handler(state, action, context)
        except Exception:
            events.emit("tool.failed", **fields)
            raise
        events.emit("tool.completed", **fields)
        return result

    return replace(spec, handler=handler)


def prepare_agents(question, participants, client, *, structured=False, events=None):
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
        registry = ToolRegistry(
            _record(spec, actions, events, profile.agent_id)
            for spec in tools_for(profile, structured=structured) if spec.corpus_tool
        )
        agent = PhilosopherAgent(profile, participant.corpus, client, registry=registry)
        agents.append((agent, actions))

    return agents


def run_stage(agent, actions, context: AgentContext, *, trace=False,
              peer_understanding=False, dialogue_acts=False, beliefs=None):
    """Execute and commit a standalone contribution immediately."""
    result, *_ = _execute_stage(
        agent, actions, context, trace=trace, peer_understanding=peer_understanding,
        dialogue_acts=dialogue_acts, beliefs=beliefs, commit=True)
    return result


def _execute_stage(agent, actions, context, *, trace, peer_understanding, dialogue_acts,
                   beliefs, commit, events=None, prepare_answer=None,
                   target_access: MemoryAccess | None = None, target_selector=None,
                   ) -> tuple[StageResult, Turn | None, AgentContext, TargetSelection | None]:
    """Measure a contribution against the last committed history."""
    key = agent.profile.agent_id
    question, stage = context.question, context.stage
    context.check(question, key)
    answer_context = context
    selection_metrics = {}
    meter = Meter(agent.model, agent_id=key, stage=stage)
    actions.clear()
    print(f"{stage.title()} | {key}")
    start = monotonic()
    turn = error = None
    revision = revision_meter = None
    corrections = []
    recovery_metrics = {}
    closing_start = None
    rejections = []

    def corrected(reason):
        corrections.append(reason)
        if events:
            events.emit("answer.retry", agent_id=key)

    def rejected(event):
        nonlocal closing_start
        rejections.append(event["code"])
        if event.get("finish"):
            recovery_metrics["retrieval_recovery"] = event["code"]
            closing_start = len(meter.usage)
        if events:
            events.emit("decision.rejected", agent_id=key, step=event["step"], code=event["code"])

    choice = reading = reading_meter = decision = act_meter = original = None
    try:
        if context.assignment and peer_understanding:
            raise ValueError("Peer understanding requires a peer message")
        if target_access is not None:
            if not peer_understanding or not dialogue_acts:
                raise ValueError("Explicit targets require peer reading and dialogue acts")
            selector = target_selector or select_target
            choice = selector(meter, agent.profile, question, target_access,
                              trace=trace, metrics=selection_metrics)
            context = replace(context, target_message_id=choice.target_message_id)
        target = context.target
        if peer_understanding and target:
            reading_meter = Meter(meter, agent_id=key, stage="peer_understanding")
            reading = read_peer(reading_meter, key, question, target, trace=trace)
            if events:
                events.emit("peer_reading.completed", agent_id=key)
            if dialogue_acts:
                if beliefs is not None:
                    revision_meter = Meter(meter, agent_id=key, stage="belief_revision")
                    revision = propose_revision(
                        revision_meter, agent.profile, question, reading, target, beliefs,
                        trace=trace)
                act_meter = Meter(meter, agent_id=key, stage="dialogue_act")
                progress = None
                if target_access and (reading.focuses_question(target) or target.act == DialogueAct.ANSWER_QUESTION):
                    discussion = discussion_state(target_access, key)
                    if reading.focuses_question(target):
                        progress = discussion.question_progress(target.id, reading.focus_ref)
                    else:
                        original = discussion.original_question(target, key)
                decision = select_act(act_meter, agent.profile, question, reading, target,
                                      agent.session.turns[-1].answer.argument, revision=revision,
                                      answered_question=original, question_progress=progress,
                                      trace=trace)
                if events:
                    events.emit("dialogue_act.selected", agent_id=key)
        # Only the answer uses the window. Keep the round's original delivery for commit.
        answer_context = context
        if decision and decision.act == DialogueAct.ACCEPT_ANSWER:
            answer_context = replace(context, accepted_question=original.text)
        if prepare_answer is not None:
            answer_context = prepare_answer(key, answer_context, reading=reading, revision=revision)
        turn = agent.session.prepare_turn(
            question, agent.corpus, meter, trace=trace,
            task_intent=TaskIntent("discuss", "corpus", "none"), agent_context=answer_context,
            on_correction=corrected, correction_metrics=recovery_metrics, on_rejection=rejected,
            reading=reading, decision=decision, revision=revision)
        if commit:
            agent.session.commit_turn(turn)
    except (ValueError, RuntimeError, OSError, HTTPException) as exc:
        turn = None
        error = f"{type(exc).__name__}: {exc}"
    answer = turn.answer if turn is not None else None
    elapsed = round((monotonic() - start) * 1000, 2)
    metrics = dict(meter.report(), turn_ms=elapsed, actions=actions.copy(),
                   correction_count=len(corrections), rejection_count=len(rejections),
                   rejection_codes=rejections)
    if closing_start is not None:
        # Include an answer correction if sent. Budget blocks incur no call.
        recovery_metrics["retrieval_recovery_calls"] = metrics["llm_calls"] - closing_start
    metrics.update(selection_metrics)
    if context.act_responses and decision:
        metrics["response_mode"] = ("dialogue" if context.response_policy().dialogue_only(decision, revision)
                                    else "corpus")
    if answer_context.answer_view:
        view = answer_context.answer_view
        metrics["context"] = dict(memory_options(view.budget), memory_chars=len(view.memory_json))
    if context.fixed_passage_ids:
        metrics["fixed_passage_ids"] = list(context.fixed_passage_ids)
    if agent.session.registry.named("answer").action is StructuredAnswer:
        accepted = isinstance(answer, StructuredAnswer)
        attempted = accepted or bool(corrections)
        metrics.update(
            **recovery_metrics,
            first_pass_valid=not corrections if attempted else None,
            correction_reasons=corrections,
            recovered=accepted if corrections else None,
        )
    if reading_meter is not None:
        metrics["peer_understanding"] = dict(reading_meter.report(), valid=reading is not None)
    if act_meter is not None:
        metrics["dialogue_act"] = dict(act_meter.report(), valid=decision is not None)
    if revision_meter is not None:
        metrics["belief_revision"] = dict(revision_meter.report(), valid=revision is not None)
    return StageResult(key, answer, error, metrics, reading, decision, revision), turn, context, choice


def _replay_opening(agent, turn):
    """Stage a frozen opening under the same commit rules as a generated turn."""
    key = agent.profile.agent_id
    meter = Meter(agent.model, agent_id=key, stage="opening")
    metrics = dict(meter.report(), replayed=True, turn_ms=0, actions=[], first_pass_valid=None,
                   correction_count=0, correction_reasons=[], recovered=None)
    return StageResult(key, turn.answer, None, metrics), turn


class RoutingError(ValueError):
    """A round could not be prepared before the first speaker ran."""


@dataclass(frozen=True)
class RoundResult:
    contexts: tuple[AgentContext, ...]
    results: tuple[StageResult, ...]
    messages: tuple[DebateMessage | None, ...]
    beliefs_after: dict[str, tuple[Belief, ...]] | None = None
    termination: RoundDecision | None = None
    # StageResult is also exported in transcripts. Keep private choices separate.
    target_selections: dict[str, TargetSelection] = field(default_factory=dict, repr=False)

    @property
    def complete(self):
        return all(r.answer is not None and r.error is None for r in self.results)

    def memory_updates(self, access: MemoryAccess, previous_private: tuple[MemoryRecord, ...]):
        """Use the same per-round changes for live publication and checkpoint replay."""
        history = extract_private_memories(access, self, previous_private)
        return history[len(previous_private):], extract_shared_memories(access)


def _publication(context, result, recipient, structured):
    """Project a contribution onto its public fields, excluding private stage data."""
    answer = result.answer
    if answer is None or result.error or recipient is None:
        return None
    target = context.target
    if structured:
        if not isinstance(answer, StructuredAnswer):
            raise ValueError("Structured exchange requires a structured answer")
        if answer.argument.dialogue_only != context.response_policy().dialogue_only(result.decision, result.revision):
            raise ValueError("Publication differs from the response evidence policy")
        if context.question_peer_id:
            validate_questions(answer.argument, (context.question_peer_id,), required=True)
        if target:
            if result.reading:
                result.reading.check(context.agent_id, target, target_refs=answer.target_refs)
                if result.decision:
                    validate_response_act(result.decision.act, target, result.reading.focus_ref,
                                          answer.argument, revision=result.revision)
            else:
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
        endorsed_refs=answer.endorsed_refs if structured else (),
        act=result.decision.act if result.decision else None,
    )


class OrchestrationRuntime:
    """One debate. The topology selects stages and recipients and decides when to stop."""

    def __init__(self, question, participants, client, *, topology, structured=False, trace=False,
                 checkpoint=None, resume=False, exchange_options=None, on_event: EventSink | None = None,
                 context_budget: ContextBudget | None = None, replay_openings_only=False, target_selector=None):
        if topology not in ("independent", "decentralized", "centralized", "hybrid"):
            raise ValueError("Unknown debate topology")
        if topology in ("centralized", "hybrid") and not structured:
            raise ValueError("The chair requires structured arguments")
        participants = tuple(participants)
        self.client = client
        self.debate_id = checkpoint.debate.debate_id if checkpoint is not None else uuid4().hex
        self.events = RuntimeEvents(self.debate_id, topology, on_event)
        self.agents = prepare_agents(question, participants, client, structured=structured,
                                     events=self.events if on_event is not None else None)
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
        self.checkpoint = checkpoint
        self.user_id = "local"
        if checkpoint is not None:
            debate = checkpoint.debate
            if (debate.question != question or debate.topology != topology
                    or tuple(p.profile for p in participants) != tuple(p.profile for p in debate.participants)
                    or debate.config.get("structured", structured) != structured):
                raise ValueError("Checkpoint does not match the debate")
            self.user_id = debate.user_id
        self.question = question
        self.topology = topology
        self.structured = structured
        self.trace = trace
        self.completed = ()
        self._private_memories: tuple[MemoryRecord, ...] = ()
        self._shared_memories: tuple[MemoryRecord, ...] = ()
        self.next_round = 1
        self.failed = False
        self.context_budget = context_budget
        if context_budget is not None:
            if not isinstance(context_budget, ContextBudget):
                raise ValueError("Expected a debate ContextBudget")
            exchange_options = dict(exchange_options or {}, context_budget=memory_options(context_budget))
        self.exchange_options = exchange_options
        self.explicit_targets = (exchange_options or {}).get("explicit_targets", False)
        if (replay_openings_only or target_selector is not None) and (
                not self.explicit_targets or not self.fixed or checkpoint is not None):
            raise ValueError("Dialogue controls require frozen openings, explicit targets and no checkpoint")
        self.target_selector = target_selector
        # Older two-round experiments also freeze the evidence for the response.
        self.fixed_evidence = bool(self.fixed) and not replay_openings_only
        if self.explicit_targets and (topology != "decentralized" or not structured or len(self.ids) != 2):
            raise ValueError("Explicit targets require a direct structured pair")
        self.question_peers = {}
        if (exchange_options or {}).get("question_addressing"):
            if topology != "decentralized" or not structured or len(self.ids) != 2:
                raise ValueError("Question addressing requires a direct structured pair")
            a, b = self.ids
            self.question_peers = {a: b, b: a}
        self.act_responses = (exchange_options or {}).get("act_responses", False)
        if self.act_responses and not (self.explicit_targets and self.question_peers):
            raise ValueError("Act-aware responses require explicit targets and addressed questions")
        self.restored = ()
        self.restored_plan = None
        self.finished = False
        self.corpus_fingerprints = {}
        if checkpoint is not None:
            self.corpus_fingerprints = {p.profile.agent_id: p.corpus.fingerprint() for p in participants}
        if resume:
            if checkpoint is None:
                raise ValueError("Resume requires a checkpoint")
            self.restored, self.restored_plan, self.finished = checkpoint.restore(self)
            self.events.round_id = self.next_round - 1 or None
        self.events.emit("debate.resumed" if resume else "debate.started")
        if self.finished:
            self.events.finish(True)

    @property
    def memory_access(self):
        """Expose only the last committed snapshot for this user and debate."""
        return MemoryAccess(self.user_id, self.debate_id, self.ids, self.topology,
                            self.next_round, self.completed, explicit_targets=self.explicit_targets)

    def shared_memories_for(self, reader: str, *, round_id: int | None = None) -> tuple[MemoryRecord, ...]:
        """Return visible public evidence by round, never a claim of lasting consensus."""
        return visible_shared(self.memory_access, reader, self._shared_memories, round_id=round_id)

    def question_threads_for(self, reader: str) -> tuple[QuestionThread, ...]:
        """Link visible publications at the last successful round boundary."""
        return question_threads(self.memory_access, reader)

    def discussion_state_for(self, reader: str) -> DiscussionState:
        return discussion_state(self.memory_access, reader)

    def target_candidates_for(self, reader: str) -> tuple[TargetCandidate, ...]:
        """Inspect possible peer targets without selecting one or advancing the round."""
        return target_candidates(self.memory_access, reader)

    def private_memories_for(self, reader: str) -> tuple[MemoryRecord, ...]:
        """Return the speaker's current commitments and accumulated peer readings."""
        return current_private(visible_private(self.memory_access, reader, self._private_memories))

    def belief_history_for(self, reader: str, belief_id: str | None = None) -> tuple[BeliefVersion, ...]:
        """Return the speaker's committed versions, including explicit withdrawals."""
        records = visible_private(self.memory_access, reader, self._private_memories)
        return tuple(r for r in records
                     if isinstance(r, BeliefVersion) and (belief_id is None or r.belief.id == belief_id))

    def retrieval_scope(self, agent_id: str, context: AgentContext, *,
                        reading: PeerReading | None = None) -> RetrievalScope:
        """Bind a stage to the scheduled speaker and the last committed memory snapshot."""
        context.check(self.question, agent_id)
        return build_scope(self.memory_access, context, self._private_memories,
                           self._shared_memories, reading=reading)

    def answer_context(self, agent_id: str, context: AgentContext, *, budget: ContextBudget,
                       reading: PeerReading | None = None, revision: Revision | None = None,
                       decisions: list[PackingDecision] | None = None) -> AgentContext:
        """Prepare one speaker request from the full delivery, leaving the round intact."""
        if context.answer_view is not None:
            raise ValueError("Expected the original stage context")
        # A window alone needs delivery validation, but no derived memory lookup.
        if context.controlled or not budget.needs_recall(context.round_id):
            context.check(self.question, agent_id)
            scope = build_scope(self.memory_access, context, (), (), reading=reading)
        else:
            scope = self.retrieval_scope(agent_id, context, reading=reading)
        if context.controlled:
            return context
        if revision is not None:
            revision.check_reading(reading)
        packed = pack_memory(scope, budget, revision, decisions=decisions)
        view = AnswerView(context, budget, reading, revision, packed)
        return replace(context, answer_view=view)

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

    def run_round(self, stage, *, recipients=None, assignments=(), controlled=False,
                  peer_understanding=False, dialogue_acts=False, beliefs=None,
                  termination=None, previous=None, chair_plan=None, final=False):
        if self.finished:
            raise RuntimeError("Cannot advance a completed debate")
        if self.failed:
            raise RuntimeError("Cannot advance after an incomplete round")
        self.events.round_id = self.next_round
        self.events.emit("round.started", stage=stage)
        try:
            return self._run_round(stage, recipients, assignments, controlled,
                                   peer_understanding, dialogue_acts, beliefs, termination,
                                   previous, chair_plan, final)
        except Exception as exc:
            self._round_failed(stage, type(exc).__name__)
            raise

    def _round_failed(self, stage, code):
        self.events.emit("round.failed", stage=stage, code=code)
        self.events.finish(False, code)

    def _run_round(self, stage, recipients, assignments, controlled,
                   peer_understanding, dialogue_acts, beliefs, termination, previous,
                   chair_plan, final):
        if self.checkpoint is not None:
            self.checkpoint.check_position(self.next_round)
        if self.fixed_evidence and self.next_round > 2:
            raise RuntimeError("Fixed openings support two rounds only")
        recipients = dict(recipients) if recipients is not None else None
        if stage == "self_critique" and (self.topology != "independent" or not self.structured):
            raise RoutingError("Self-critique requires independent structured openings")
        if chair_plan is not None:
            if assignments or chair_plan.error:
                raise RoutingError("Expected a single successful chair plan")
            assignments = chair_plan.messages
        elif self.checkpoint is not None and assignments:
            raise RoutingError("Checkpoint requires the full chair plan")
        assignments = tuple(assignments)
        self._check_routes(recipients, assignments)
        access = self.memory_access
        try:
            contexts = tuple(
                AgentContext(self.question, key, self.next_round, stage,
                             access.inbox(key, assignments),
                             question_peer_id=self.question_peers.get(key),
                             act_responses=self.act_responses and stage == "response",
                             fixed_passage_ids=self.fixed[key].answer.citations
                             if self.fixed_evidence and self.next_round == 2 else (), controlled=controlled)
                for key in self.ids
            )
            if assignments and any(not ctx.assignment or bool(ctx.peers) != (self.topology == "hybrid")
                                   for ctx in contexts):
                raise ValueError("Incomplete chaired delivery")
        except ValueError as exc:
            raise RoutingError(str(exc)) from exc

        # All speakers see the same snapshot, even when executed sequentially.
        # A failed batch remains auditable but cannot feed another round.
        self.failed = True
        staged = []
        # Stage traces beside the private turns, outside metrics, events and transcripts.
        traces = {}
        selections = {}
        for (agent, actions), context in zip(self.agents, contexts):
            key = context.agent_id
            self.events.emit("agent.started", agent_id=key, stage=stage)
            try:
                if self.fixed and self.next_round == 1:
                    result, turn = _replay_opening(agent, self.fixed[key])
                else:
                    decisions = [] if self.checkpoint is not None and not controlled else None
                    prepare_answer = (partial(self.answer_context, budget=self.context_budget, decisions=decisions)
                                      if self.context_budget is not None else None)
                    result, turn, context, choice = _execute_stage(
                        agent, actions, context, trace=self.trace, commit=False, events=self.events,
                        target_access=access if self.explicit_targets and stage == "response" else None,
                        target_selector=self.target_selector,
                        prepare_answer=prepare_answer,
                        peer_understanding=peer_understanding, dialogue_acts=dialogue_acts,
                        beliefs=beliefs.get(key) if beliefs else None)
                    if choice is not None:
                        selections[key] = choice
                    if decisions is not None:
                        traces[key] = RetrievalTrace(self.debate_id, key, context.round_id,
                                                     False, tuple(decisions))
            except Exception as exc:
                reason = type(exc).__name__
                print(f"{stage} | {key} failed: {reason}", file=sys.stderr)
                self.events.emit("agent.failed", agent_id=key, stage=stage, reason=reason)
                raise
            reason = None
            if result.error:
                prefix = "After answer retry: " if result.metrics.get("correction_count") else ""
                reason = prefix + public_failure_reason(result.error)
                print(f"{stage} | {key} failed: {reason}", file=sys.stderr)
            self.events.emit("agent.failed" if result.error else "agent.completed", reason=reason,
                             agent_id=key, stage=stage, llm_calls=result.metrics["llm_calls"],
                             input_tokens=result.metrics["input_tokens"],
                             output_tokens=result.metrics["output_tokens"])
            staged.append((result, turn, context))
        results, turns, contexts = zip(*staged)
        messages = tuple(
            _publication(context, result, recipients[context.agent_id] if recipients else None,
                         self.structured)
            for context, result in zip(contexts, results)
        )
        batch = RoundResult(contexts, results, messages)
        if batch.complete:
            batch = replace(batch, target_selections=selections)
            if beliefs is not None:
                updated = {
                    result.agent_id: initialize(message) if self.next_round == 1 else
                    result.revision.apply(beliefs[result.agent_id], message)
                    for result, message in zip(results, messages)
                }
                batch = replace(batch, beliefs_after=updated)
            if termination is not None:
                self.events.emit("assessment.started")
                decision = termination.check(
                    self.client, self.question, self.completed + messages, previous,
                    trace=self.trace)
                self.events.emit("assessment.failed" if decision.error else "assessment.completed")
                batch = replace(batch, termination=decision)
                final = final or bool(decision.stop_reason)
            self._commit_round(turns, batch, beliefs, chair_plan, final, traces)
            self.events.committed(batch, assignments, final)
        else:
            self._round_failed(stage, "agent_failure")
        return batch

    def _commit_round(self, turns, batch, beliefs, chair_plan, final, traces):
        """Roll back local appends if any speaker or the durable commit fails."""
        previous = self.completed
        round_id = self.next_round
        sizes = [len(agent.session.turns) for agent, _ in self.agents]
        try:
            published = previous + tuple(m for m in batch.messages if m is not None)
            snapshot = MemoryAccess(self.user_id, self.debate_id, self.ids, self.topology,
                                    round_id + 1, published, explicit_targets=self.explicit_targets)
            private, shared = batch.memory_updates(snapshot, self._private_memories)
            memories = self._private_memories + private
            shared_history = self._shared_memories + shared
            for (agent, _), turn in zip(self.agents, turns):
                agent.session.commit_turn(turn)
            if self.checkpoint is not None:
                self.checkpoint.commit(batch, published, beliefs, chair_plan, final,
                                       self.corpus_fingerprints, self.exchange_options, private + shared, traces)
            self.completed = published
            self._private_memories = memories
            self._shared_memories = shared_history
            self.next_round = round_id + 1
            self.finished = final
            self.failed = False
        finally:
            if self.failed:
                for (agent, _), size in zip(self.agents, sizes):
                    del agent.session.turns[size:]
                self.completed = previous
                self.next_round = round_id
