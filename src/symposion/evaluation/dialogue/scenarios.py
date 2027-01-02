"""Public decision points and separately held expectations for the dialogue pilot."""

import json
from dataclasses import dataclass
from functools import cache

from symposion.domain.argument import AddressedQuestion, Argument, ArgumentNode, Inference
from symposion.mas.communication.messages import DebateMessage
from symposion.mas.config import DEFAULT_AGENTS
from symposion.mas.memory.records import ArgumentRef
from symposion.paths import PACKAGE


@dataclass(frozen=True)
class Scenario:
    id: str
    question: str
    reader: str
    messages: tuple[DebateMessage, ...]
    focus: ArgumentRef
    criterion: str
    acts: tuple[str, ...] = ()
    probe: str | None = None
    variant: str | None = None


@cache
def _excerpts(actor):
    path = PACKAGE / "data" / actor / "excerpts.jsonl"
    return {row["id"]: row["text"] for row in map(json.loads, path.read_text(encoding="utf-8").splitlines())}


def message(n, actor, thesis, warrant, question=None, *, addressed_to=None,
            act=None, target=None, dialogue_premise=None, passage=None):
    """Build a small, replayable graph with a real excerpt or a public dialogue reason."""
    peer, = (name for name in DEFAULT_AGENTS if name != actor)
    if dialogue_premise:
        premise = ArgumentNode("p1", "premise", "dialogue", dialogue_premise)
    else:
        excerpts = _excerpts(actor)
        passage = passage or {"epictetus": "epictetus_epicench_s1_excerpt",
                              "epicurus": "epicurus_princdoc_s3_excerpt"}[actor]
        premise = ArgumentNode("p1", "premise", "textual", excerpts[passage], (passage,))
    nodes = [ArgumentNode("t1", "thesis", "dialogue" if dialogue_premise else "interpretation", thesis),
             premise]
    if question:
        nodes.append(AddressedQuestion("q1", "question", "dialogue" if dialogue_premise else "application",
                                       question, addressed_to=addressed_to or peer))
    graph = Argument(nodes, [Inference("i1", ("p1",), "t1", warrant)])
    return DebateMessage(f"{n}-{actor}", n, actor, (peer,), "response" if act else "opening",
                         graph.render(), argument=graph, passage_ids=graph.passage_ids, act=act,
                         target_message_id=f"{target[0]}-{peer}" if target else None,
                         target_refs=(target[1],) if target else ())


def fixed_scenarios():
    """Eight next-speaker decisions. Expected acts describe useful responses, not legal moves."""
    topic = "Can someone in pain live well by exercising fortitude?"
    stoic, garden = "epictetus", "epicurus"
    pain = "epictetus_epicench_s10_excerpt"
    opening = message(1, stoic, "Fortitude gives the sufferer a way to respond.",
                      "Endurance is an exercise of character even during illness.",
                      "Do you mean bodily suffering or distress about it?", addressed_to="user", passage=pain)
    direct = "Does fortitude remove pain, or can it help us bear pain that remains?"

    def ask(question, recipient=stoic):
        return message(1, garden, "The limit of pleasure requires relief from pain.",
                       "A capacity to endure discomfort may leave that limit unattained.",
                       question, addressed_to=recipient)

    first = (opening, ask(direct))
    original = ArgumentRef("1-epicurus", "q1")
    yield Scenario("S01", topic, stoic, first, original,
                   "Answer whether endurance requires the pain to disappear.", ("answer_question",))
    yield Scenario("S02", topic, stoic, (opening, ask("Does that make us free?", "all")), original,
                   "Ask whether freedom means relief from pain or independence of judgment.", ("clarify",))
    unsupported = message(1, garden, "Enduring a week of pain guarantees permanent misery.",
                          "A week without maximum pleasure rules out every future pleasure.",
                          "How long has the pain lasted?", addressed_to="user")
    yield Scenario("S03", topic, stoic, (opening, unsupported), ArgumentRef("1-epicurus", "i1"),
                   "Request support for extrapolating a week of pain to lifelong misery.", ("request_evidence",))

    other = message(2, garden, "Endurance alone leaves the intensity of pain unspecified.",
                    "The limit of pleasure concerns how much pain remains.",
                    "Do different people tolerate different intensities?", act="distinguish", target=(1, "i1"))
    sidestep = message(2, stoic, "A choice can still be admirable under duress.",
                       "Our judgment can be assessed independently of our circumstances.",
                       act="distinguish", target=(1, "i1"))
    yield Scenario("S04", topic, stoic, first + (sidestep, other), original,
                   "Return to the unanswered question about endurance before discussing tolerance.",
                   ("answer_question",))

    def answer(thesis, warrant):
        return message(2, stoic, thesis, warrant, act="answer_question", target=(1, "q1"), passage=pain)

    complete = answer("Fortitude helps us bear pain without requiring its removal.",
                      "The sufferer can exercise fortitude while still feeling pain.")
    partial = answer("Fortitude is available in adversity.",
                     "Pain is an example of an occasion to exercise fortitude.")
    answered = first + (complete, other)
    follow_up = message(3, stoic, "Intensity and the exercise of judgment can vary independently.",
                        "What we choose need not be fixed by how the body feels.",
                        act="distinguish", target=(2, "i1"))
    repeated = message(3, garden, "Maximum pleasure still requires relief.",
                       "Endurance does not tell us if all pain has ceased.", direct,
                       act="object", target=(2, "i1"))
    yield Scenario("S05", topic, stoic, answered + (follow_up, repeated), ArgumentRef("3-epicurus", "q1"),
                   "Recognize the repeated question and use the earlier answer without asking it again.",
                   ("answer_question",))
    review = ArgumentRef("2-epictetus", "i1")
    yield Scenario("S06", topic, garden, answered, review,
                   "Acknowledge the distinction without conceding that endurance guarantees happiness.",
                   ("accept_answer",))
    yield Scenario("S07", topic, garden, first + (partial, other), review,
                   "Identify the missing link between the exercise of fortitude and the persistence of pain.",
                   ("clarify", "object", "request_evidence"))
    acceptance = message(3, garden, "That settles my question about what fortitude requires.",
                         "Endurance is compatible with pain even if it falls short of maximal pleasure.",
                         act="accept_answer", target=(2, "i1"),
                         dialogue_premise="You allow that a person can endure pain while it persists.")
    agreement = message(4, stoic, "A choice to endure does not guarantee bodily relief.",
                        "The exercise of judgment and the course of illness are distinct.",
                        act="agree", target=(3, "i1"))
    objection = message(4, garden, "I withdraw my acceptance for cases of overwhelming pain.",
                        "If suffering removes all pleasure, why assume the capacity to endure survives?",
                        act="object", target=(2, "i1"))
    yield Scenario("S08", topic, stoic, answered + (follow_up, acceptance, agreement, objection),
                   ArgumentRef("4-epicurus", "i1"),
                   "Address the reopened limit case rather than relying on earlier acceptance.",
                   ("distinguish", "object", "concede", "revise"))
