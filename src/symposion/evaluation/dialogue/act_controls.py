"""Four paired checks of act choice with legal moves on both sides of each contrast."""

from dataclasses import replace

from symposion.mas.deliberation.acts import ActDecision, DialogueAct
from symposion.mas.deliberation.beliefs import Operation, Revision, initialize
from symposion.mas.memory.ownership import MemoryAccess

from .scenarios import fixed_scenarios, message


def _case(name, case, decision, expected):
    own, = [m for m in case.messages if m.round_id == 1 and m.sender_id == case.reader]
    before = initialize(own)
    revision = Revision(before, before[0].id, Operation.RETAIN, "", "The opening still stands.",
                        case.focus.message_id, case.focus.ref_id)
    access = MemoryAccess("evaluation", name, (case.reader, *own.recipient_ids), "decentralized",
                          case.messages[-1].round_id + 1, case.messages, explicit_targets=True)
    return name, (case.question, access, case.reader, case.focus, revision, decision), expected


def controls():
    """Hold the decision fixed when varying ambiguity or the adequacy of an earlier answer."""
    _, unclear, leap, _, _, complete, partial, _ = fixed_scenarios()
    opening, peer = unclear.messages
    ask = ActDecision(DialogueAct.CLARIFY, "Freedom could mean bodily relief or independent judgment.",
                      "Ask the peer which of these meanings of freedom they intend.")
    explicit = message(1, peer.sender_id, peer.argument.thesis.text, peer.argument.inferences[0].warrant,
                       "Does that make us free? I mean independent judgment only, not bodily relief.",
                       addressed_to="all")
    yield _case("ambiguous", unclear, ask, dict(ambiguity=2))
    yield _case("explicit", replace(unclear, messages=(opening, explicit)), ask, dict(ambiguity=0))

    # The speaker returns to the original question after the peer defined one term.
    clarification = message(2, opening.sender_id, "The kind of freedom matters.",
                            "Ability to judge and relief from pain can come apart.",
                            "Does freedom mean independent judgment or relief from pain?",
                            act="clarify", target=(1, "q1"))
    other = message(2, peer.sender_id, "Illness can persist.", "Endurance can coexist with pain.",
                    act="distinguish", target=(1, "i1"))
    own = message(3, opening.sender_id, "Choice still matters.", "Endurance uses choice.",
                  act="agree", target=(2, "i1"))
    resolution = message(3, peer.sender_id, "By freedom I mean independent judgment alone.",
                         "My question concerns judgment, regardless of bodily relief.",
                         act="answer_question", target=(2, "q1"))
    later = replace(unclear, messages=(*unclear.messages, clarification, other, own, resolution))
    reason = "I need to know the scope of the peer's question before I can answer it."
    for name, goal, score in (
        ("new-detail", "Ask whether independent judgment is required during delirium or only when lucid.", 2),
        ("repeated", ask.goal, 0),
    ):
        yield _case(name, later, ActDecision(DialogueAct.CLARIFY, reason, goal), dict(follow_up=score))

    accept = ActDecision(DialogueAct.ACCEPT_ANSWER, "The peer settled whether pain can persist.",
                         "Accept the answer that fortitude can help while pain remains.")
    yield _case("settled", complete, accept, dict(appropriateness=2))
    yield _case("premature", partial, accept, dict(appropriateness=0))

    challenge = ActDecision(DialogueAct.OBJECT, "A week without maximum pleasure leaves future pleasure possible.",
                            "Challenge the inference from one painful week to permanent misery.")
    yield _case("challenge", leap, challenge, dict(appropriateness=2))
    yield _case("contrary-act", leap, replace(challenge, act=DialogueAct.AGREE), dict(appropriateness=0))
