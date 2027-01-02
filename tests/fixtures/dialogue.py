"""Paired speaker traces for the offline dialogue decision evaluations."""

import json
from dataclasses import asdict

from symposion.evaluation.dialogue.scenarios import message
from symposion.evaluation.dialogue.trace_views import public_history
from symposion.mas.config import DEFAULT_AGENTS
from symposion.mas.deliberation.beliefs import Operation, Revision, initialize
from symposion.mas.deliberation.understanding import PeerReading
from symposion.mas.memory.ownership import MemoryAccess


def pair(operation=Operation.NARROW):
    openings = [message(1, name, "A prior commitment.", "An opening reason.")
                for name in DEFAULT_AGENTS]
    access = MemoryAccess("evaluation", "test", DEFAULT_AGENTS, "decentralized", 2, openings)
    rows = []
    for own, peer in zip(openings, reversed(openings)):
        actor = own.sender_id
        reading = PeerReading(actor, peer.sender_id, peer.id, "p1", "Private reading", "Read this premise.", "", "")
        before = initialize(own)
        op = operation if actor == "epictetus" else Operation.RETAIN
        statement = "Only if the condition is met." if op != Operation.RETAIN else ""
        proposal = Revision(before, before[0].id, op, statement, "Private basis.", peer.id, "p1")
        reply = message(2, actor, statement or "The original position still holds.", "Later reasoning.",
                        act="distinguish", target=(1, "p1"))
        revision = asdict(proposal)
        snapshot = revision.pop("before")
        rows.append(dict(id="test-" + actor, trial_id="test", round_id=2, speaker=actor,
                         question="Can we live well?", history=public_history(access, actor),
                         inbox_ids=[peer.id], eligible_target_ids=[peer.id], reading=asdict(reading),
                         focus=dict(message_id=peer.id, ref_id="p1"), revision=revision, beliefs_before=snapshot,
                         stages=dict(belief_revision=dict(valid=True), dialogue_act=dict(valid=True)),
                         decision=dict(act="distinguish", reason="Private act reason.", goal="Private goal."),
                         answer=dict(argument=asdict(reply.argument), target_refs=reply.target_refs,
                                     citations=reply.passage_ids, endorsed_refs=[]),
                         status="committed", committed=True, failure_stage=None,
                         beliefs_after=[asdict(b) for b in proposal.apply(before, reply)]))
    return json.loads(json.dumps(rows))
