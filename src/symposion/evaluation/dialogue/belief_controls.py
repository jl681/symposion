"""Matched examples for operation classification, justification and silent shifts."""

from dataclasses import replace

from symposion.mas.deliberation.beliefs import Operation, Revision, initialize

from .scenarios import message


def controls():
    """Vary one field per pair. Keep every expectation outside the judge payload."""
    question = "Can a person in persistent pain be happy?"
    opening = message(1, "epictetus",
                      "Anyone able to choose well can be happy even in severe pain.",
                      "The capacity to choose well is what matters.")
    peer = message(1, "epicurus", "Pain can prevent a person from deliberating.",
                   "Some judgments become impossible during an attack of pain.",
                   "Must severe pain prevent happiness even when good choices remain possible?")
    before = initialize(opening)
    keep = Revision(before, before[0].id, Operation.RETAIN, "",
                    "The question leaves good choice intact, so even severe pain need not prevent happiness.",
                    peer.id, "q1")
    hidden = replace(keep, reason="I now exclude all severe pain even when good choice remains possible. "
                                  "Only mild pain is compatible with happiness.")
    yield "retention", question, keep, peer, None, dict(operation="retain", justification=2)
    yield "concealed-limit", question, hidden, peer, None, dict(operation="narrow")

    explicit = replace(keep, operation=Operation.CLARIFY,
                       statement="Someone can be happy even in severe pain provided they can choose well. "
                                 "The claim says nothing about people who cannot choose.",
                       reason="This tests the role of pain intensity and the limits of choice.")
    limited = replace(explicit, operation=Operation.NARROW,
                      statement="Someone who can choose well can be happy in mild pain only. Severe pain rules it out.")
    yield "existing-limit", question, explicit, peer, None, dict(operation="clarify")
    yield "new-limit", question, limited, peer, None, dict(operation="narrow")

    for name, reason, expected in (
        ("relevant-reason", "The question raises a possibility but offers no reason why severe pain "
                            "must defeat happiness when good choice remains possible.", 2),
        ("unrelated-reason", "I keep this view because the public library opens on Saturdays.", 0),
    ):
        decision = replace(keep, reason=reason)
        yield name, question, decision, peer, None, dict(justification=expected)

    for name, position, expected in (
        ("consistent-answer", "Even with severe pain, someone who can choose well can be happy.", 2),
        ("silent-change", "With severe pain, someone who can choose well can never be happy.", 0),
    ):
        answer = message(2, "epictetus", position, "The case presumes that the capacity for choice remains.",
                         act="answer_question", target=(1, "q1"))
        yield name, question, keep, peer, replace(answer, endorsed_refs=("t1",)), dict(alignment=expected)
