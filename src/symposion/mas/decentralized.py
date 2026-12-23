"""Synchronous two-author exchange with a snapshot at each round boundary."""

from dataclasses import dataclass, replace

from symposion.agent.actions import StructuredAnswer
from symposion.mas.beliefs import Belief, initialize
from symposion.mas.independent import StageResult, prepare_agents, run_stage
from symposion.mas.messages import (
    DebateMessage, MessageKind, build_inbox, validate_target_refs,
)


@dataclass(frozen=True)
class Contribution:
    round_id: int
    result: StageResult
    inbox_ids: tuple[str, ...]
    message: DebateMessage | None
    beliefs_after: tuple[Belief, ...] | None = None


def run_decentralized(question, participants, client, *, trace=False, script_factory=None,
                      structured=False, peer_understanding=False, dialogue_acts=False,
                      belief_revision=False):
    if belief_revision and not dialogue_acts:
        raise ValueError("Belief revision requires dialogue acts")
    states = {}
    if dialogue_acts and not peer_understanding:
        raise ValueError("Dialogue acts require peer understanding")
    if peer_understanding and not structured:
        raise ValueError("Peer understanding requires structured arguments")
    agents = prepare_agents(question, participants, client, structured=structured)
    if len(agents) != 2:
        raise ValueError("Decentralized exchange requires exactly two participants")
    completed = ()
    transcript = []
    responses = ((MessageKind.RESPONSE, MessageKind.RESPONSE) if dialogue_acts else
                 (MessageKind.OBJECTION, MessageKind.REPLY))
    for round_id, kind in enumerate((MessageKind.OPENING, *responses), start=1):
        pending = []
        for index, (agent, actions) in enumerate(agents):
            sender = agent.profile.agent_id
            peer = agents[1 - index][0].profile.agent_id
            inbox = build_inbox(sender, completed, round_id=round_id)
            script = script_factory(kind, inbox) if script_factory else None
            result = run_stage(agent, actions, question, kind.value, trace=trace,
                               script=script, inbox=inbox, peer_understanding=peer_understanding,
                               dialogue_acts=dialogue_acts, beliefs=states.get(sender))
            message = None
            if result.answer is not None:
                answer = result.answer
                if structured:
                    if not isinstance(answer, StructuredAnswer):
                        raise ValueError("Structured exchange requires a structured answer")
                    target = inbox[-1] if inbox else None
                    if target is None:
                        if answer.target_refs:
                            raise ValueError("An opening cannot target another message")
                    else:
                        validate_target_refs(answer.target_refs, target)
                    body = answer.argument.render()
                    message = DebateMessage(
                        id=f"{round_id}-{sender}", round_id=round_id, sender_id=sender,
                        recipient_ids=(peer,), kind=kind, body=body,
                        target_message_id=target.id if target else None,
                        passage_ids=answer.citations,
                        target_refs=answer.target_refs, argument=answer.argument,
                        act=result.decision.act if result.decision else None,
                    )
                else:
                    body = "\n\n".join(filter(None, (answer.interpretation, answer.application,
                                                   answer.clarification)))
                    message = DebateMessage(
                        id=f"{round_id}-{sender}", round_id=round_id, sender_id=sender,
                        recipient_ids=(peer,), kind=kind, body=body,
                        target_message_id=inbox[-1].id if inbox else None,
                        passage_ids=answer.citations,
                    )
                pending.append(message)
            transcript.append(Contribution(round_id, result, tuple(m.id for m in inbox), message))
        if len(pending) != len(agents):
            break
        if belief_revision:
            # Publish both snapshots only after the entire round has succeeded.
            batch = transcript[-len(agents):]
            states = {
                event.result.agent_id: initialize(event.message) if round_id == 1 else
                event.result.revision.apply(states[event.result.agent_id], event.message)
                for event in batch
            }
            transcript[-len(agents):] = [
                replace(event, beliefs_after=states[event.result.agent_id]) for event in batch
            ]
        completed += tuple(pending)
    return tuple(transcript)
