"""Synchronous two-author exchange with a snapshot at each round boundary."""

from dataclasses import asdict, dataclass, replace

from symposion.mas.communication.messages import DebateMessage, MessageKind
from symposion.mas.config import validate_exchange
from symposion.mas.deliberation.beliefs import Belief
from symposion.mas.deliberation.termination import RoundDecision, TerminationPolicy
from symposion.mas.runtime import OrchestrationRuntime, StageResult


@dataclass(frozen=True)
class Contribution:
    round_id: int
    result: StageResult
    inbox_ids: tuple[str, ...]
    message: DebateMessage | None
    beliefs_after: tuple[Belief, ...] | None = None
    termination: RoundDecision | None = None


def run_decentralized(question, participants, client, *, trace=False, controlled=False,
                      structured=False, matched_rounds=False, peer_understanding=False, dialogue_acts=False,
                      belief_revision=False, termination: TerminationPolicy | None = None,
                      checkpoint=None, resume=False, on_event=None, context_budget=None,
                      question_addressing=False, explicit_targets=False, act_responses=False,
                      replay_openings_only=False, target_selector=None):
    previous = None
    states = {}
    options = dict(matched_rounds=matched_rounds, peer_understanding=peer_understanding,
                   dialogue_acts=dialogue_acts, belief_revision=belief_revision,
                   termination=asdict(termination) if termination else None, controlled=controlled)
    validate_exchange(dict(options, structured_arguments=structured,
                           dynamic_termination=termination is not None))
    if question_addressing:
        if not structured or matched_rounds or controlled:
            raise ValueError("Question addressing requires a direct structured debate")
        options["question_addressing"] = True
    if explicit_targets:
        if not dialogue_acts or controlled:
            raise ValueError("Explicit targets require dialogue acts in a direct debate")
        options["explicit_targets"] = True
    if act_responses:
        options["act_responses"] = True
    runtime = OrchestrationRuntime(question, participants, client, topology="decentralized",
                                   structured=structured, trace=trace, checkpoint=checkpoint,
                                   resume=resume, exchange_options=options, on_event=on_event,
                                   context_budget=context_budget, replay_openings_only=replay_openings_only,
                                   target_selector=target_selector)
    if len(runtime.ids) != 2:
        raise ValueError("Decentralized exchange requires exactly two participants")
    a, b = runtime.ids
    recipients = {a: b, b: a}
    transcript = []
    limit = 2 if matched_rounds else (termination.max_rounds if termination else 3)
    if len(runtime.restored) > limit or (len(runtime.restored) == limit and not runtime.finished):
        raise ValueError("Round limit differs from the checkpoint")
    for round_id in range(1, limit + 1):
        if round_id == 1:
            kind = MessageKind.OPENING
        elif dialogue_acts:
            kind = MessageKind.RESPONSE
        else:
            kind = MessageKind.OBJECTION if round_id == 2 else MessageKind.REPLY
        if round_id <= len(runtime.restored):
            batch = runtime.restored[round_id - 1]
            if (batch.contexts[0].stage != kind.value
                    or (batch.beliefs_after is not None) != belief_revision
                    or (batch.termination is not None) != (termination is not None)
                    or (round_id > 1 and any((r.reading is not None) != peer_understanding
                                             for r in batch.results))):
                raise ValueError("Exchange options differ from checkpoint")
        else:
            batch = runtime.run_round(
                kind.value, recipients=recipients, beliefs=states if belief_revision else None,
                termination=termination, previous=previous, final=round_id == limit,
                controlled=controlled and round_id == 2,
                peer_understanding=peer_understanding, dialogue_acts=dialogue_acts,
            )
        events = [
            Contribution(round_id, result, tuple(m.id for m in ctx.inbox), message)
            for ctx, result, message in zip(batch.contexts, batch.results, batch.messages)
        ]
        if not batch.complete:
            transcript.extend(events)
            if termination:
                transcript[-1] = replace(transcript[-1], termination=RoundDecision("agent_failure"))
            break
        if belief_revision:
            states = batch.beliefs_after
            events = [
                replace(event, beliefs_after=states[event.result.agent_id]) for event in events
            ]
        transcript.extend(events)
        if termination:
            decision = batch.termination
            transcript[-1] = replace(transcript[-1], termination=decision)
            previous = decision.assessment
            if decision.stop_reason:
                break
        if runtime.finished and round_id == len(runtime.restored):
            break
    return tuple(transcript)
