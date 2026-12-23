"""Synchronous two-author exchange with a snapshot at each round boundary."""

from dataclasses import dataclass, replace

from symposion.mas.beliefs import Belief, initialize
from symposion.mas.runtime import OrchestrationRuntime, StageResult
from symposion.mas.termination import RoundDecision, TerminationPolicy
from symposion.mas.messages import DebateMessage, MessageKind


@dataclass(frozen=True)
class Contribution:
    round_id: int
    result: StageResult
    inbox_ids: tuple[str, ...]
    message: DebateMessage | None
    beliefs_after: tuple[Belief, ...] | None = None
    termination: RoundDecision | None = None


def run_decentralized(question, participants, client, *, trace=False, script_factory=None, controlled=False,
                      structured=False, matched_rounds=False, peer_understanding=False, dialogue_acts=False,
                      belief_revision=False, termination: TerminationPolicy | None = None):
    if matched_rounds and (not structured or peer_understanding or termination):
        raise ValueError("Matched rounds require fixed structured exchange")
    if termination and not dialogue_acts:
        raise ValueError("Dynamic termination requires dialogue acts")
    previous = None
    if belief_revision and not dialogue_acts:
        raise ValueError("Belief revision requires dialogue acts")
    states = {}
    if dialogue_acts and not peer_understanding:
        raise ValueError("Dialogue acts require peer understanding")
    if peer_understanding and not structured:
        raise ValueError("Peer understanding requires structured arguments")
    runtime = OrchestrationRuntime(question, participants, client, topology="decentralized",
                                   structured=structured, trace=trace)
    if len(runtime.ids) != 2:
        raise ValueError("Decentralized exchange requires exactly two participants")
    a, b = runtime.ids
    recipients = {a: b, b: a}
    transcript = []
    limit = 2 if matched_rounds else (termination.max_rounds if termination else 3)
    while runtime.next_round <= limit:
        round_id = runtime.next_round
        if round_id == 1:
            kind = MessageKind.OPENING
        elif dialogue_acts:
            kind = MessageKind.RESPONSE
        else:
            kind = MessageKind.OBJECTION if round_id == 2 else MessageKind.REPLY
        batch = runtime.run_round(
            kind.value, recipients=recipients, beliefs=states, controlled=controlled and round_id == 2,
            script_for=(lambda ctx: script_factory(kind, ctx.inbox)) if script_factory else None,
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
            # Publish both snapshots only after the entire round has succeeded.
            states = {
                event.result.agent_id: initialize(event.message) if round_id == 1 else
                event.result.revision.apply(states[event.result.agent_id], event.message)
                for event in events
            }
            events = [
                replace(event, beliefs_after=states[event.result.agent_id]) for event in events
            ]
        transcript.extend(events)
        if termination:
            decision = termination.check(client, question, runtime.completed, previous,
                                         trace=trace, scripted=script_factory is not None)
            transcript[-1] = replace(transcript[-1], termination=decision)
            previous = decision.assessment
            if decision.stop_reason:
                break
    return tuple(transcript)
