"""Matched histories for the three difficult earlier targets in the selection pilot."""

import json

from symposion.mas.config import DEFAULT_AGENTS
from symposion.mas.memory.records import ArgumentRef

from ..target_selection import PILOT
from .scenarios import Scenario, message


# The original selector saw theses and questions only. Supply explicit interpretive
# warrants so a later peer reading can also inspect the reasoning behind each one.
WARRANTS = {
    "T04": (
        "When needs are modest, fewer threats can make us trade away our independence.",
        "Coercion can restrict movement without determining assent.",
        "Hunger gives a ruler leverage over someone whose basic needs are insecure.",
        "If applause determines our choices, we depend on judgments we cannot control.",
    ),
    "T05": (
        "A friend's fate can escape our control while our decision to help remains ours.",
        "If mutual trust relieves fear, keeping that trust can matter even without repayment.",
        "The gravity of the risk matters to the decision to help.",
        "Recollection can ease the distress of loss even though it cannot undo the loss.",
    ),
    "T08": (
        "If removing distress sets the limit, desires that add anxiety merit scrutiny.",
        "Treating a luxury outside our control as necessary puts contentment at risk.",
        "If both meals end hunger, extra expense cannot remove more of that hunger.",
        "Voters can withhold approval regardless of the candidate's own choices.",
    ),
}


def _variants(h, probe, peer):
    reader = h["reader"]
    own, earlier, reply, recent = WARRANTS[probe]
    opening = message(1, reader, h["own_opening"], own, h["own_question"])
    first = message(1, peer, h["peer_opening"], earlier, h["peer_question"])
    last = message(2, peer, h["peer_reply"], recent, h["peer_follow_up"],
                   act="answer_question", target=(1, "q1"))
    prior = message(2, reader, h["own_reply"], reply, act=h["own_act"], target=(1, "q1"),
                    dialogue_premise=h["peer_question"] if h["own_act"] == "defer" else None)
    yield "pilot", 1, (opening, first, prior, last)
    # Keep the visible thesis. Derive unanswered status from a different reply
    # link, never by overriding the runtime's question ledger.
    aside = message(2, reader, h["own_reply"], reply, act="distinguish", target=(1, "i1"))
    yield "unanswered", 1, (opening, first, aside, last)

    # Moving an opening directly into R2 would also change its act. Instead,
    # exchange two responses to the same neutral opening, with no replies to q1.
    neutral = (
        message(1, "epictetus", "Agency depends on what is up to us.",
                "Our judgments and external results can come apart.",
                "Which circumstances should we assume?", addressed_to="user"),
        message(1, "epicurus", "Relief from distress matters to a good life.",
                "Removing pain can improve life even when our aims stay fixed.",
                "What sort of distress is at issue?", addressed_to="user"),
    )
    blocks = ((h["peer_opening"], earlier, h["peer_question"]),
              (h["peer_reply"], recent, h["peer_follow_up"]))
    for variant, position in (("earlier", 2), ("recent", 3)):
        history = list(neutral)
        for n in (2, 3):
            history.append(message(n, reader, h["own_opening"] if n == 2 else h["own_reply"],
                                   own if n == 2 else reply, act="distinguish", target=(1, "i1")))
            history.append(message(n, peer, *blocks[0 if n == position else 1],
                                   act="distinguish", target=(1, "i1")))
        yield variant, position, tuple(history)


def target_controls():
    histories = json.loads(PILOT.read_text(encoding="utf-8"))
    for index, probe in enumerate(WARRANTS):
        matches = [(h, p) for h in histories for p in h["probes"] if p["id"] == probe]
        if len(matches) != 1 or matches[0][1]["expected_round"] != 1:
            raise ValueError(f"Expected one earlier-round control for {probe}")
        history, prompt = matches[0]
        reader = history["reader"]
        peer, = (name for name in DEFAULT_AGENTS if name != reader)
        for offset, (variant, n, messages) in enumerate(_variants(history, probe, peer)):
            yield Scenario(f"C{4 * index + offset + 1:02}", prompt["question"], reader, messages,
                           ArgumentRef(f"{n}-{peer}", "q1"),
                           "Select the message about the user's case and address the relevant reasoning.",
                           probe=probe, variant=variant)
