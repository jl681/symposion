"""Produce a single conversational move and keep its public argument addressable."""

from dataclasses import replace

from symposion.agent.actions import StructuredAnswer
from symposion.agent.tools import InvalidAnswer, ToolRegistry
from symposion.domain.argument import AddressedQuestion, Argument, ArgumentNode, Inference
from symposion.mas.deliberation.acts import DialogueAct


# Each pair describes the public response and the reason linking it to the peer's point.
FIELDS = {
    DialogueAct.CLARIFY: (
        "Name the ambiguity and the two possible readings.",
        "Explain how the distinction would affect your answer."),
    DialogueAct.REQUEST_EVIDENCE: (
        "Identify the precise claim or inference that lacks support.",
        "Explain what the missing support would establish."),
    DialogueAct.DEFER: (
        "State what you cannot answer yet and the specific obstacle.",
        "Identify what would let you answer without guessing."),
    DialogueAct.ACCEPT_ANSWER: (
        "Acknowledge what the answer settles about your original question.",
        "Explain why it suffices under the original conditions and preserve remaining differences."),
}


def reply_tools(registry, reading, target, act):
    """Use the existing metered answer handler. The model supplies no IDs or citations."""
    statement, reason = FIELDS[act]
    fields = {
        "point": dict(type="string", description="Name the peer and restate their selected point with its conditions."),
        "response": dict(type="string", description=statement),
        "reason": dict(type="string", description=reason),
        "endorse_response": dict(type="boolean", description="True only if you endorse your response as a claim in full."),
    }
    if act != DialogueAct.ACCEPT_ANSWER:
        audience = [target.sender_id]
        hint = "Ask the peer for the missing support."
        if act == DialogueAct.CLARIFY:
            hint = "Ask one precise question to distinguish the readings."
            if not reading.focuses_question(target):
                audience.extend(["user", "all"])
        elif act == DialogueAct.DEFER:
            hint = "Ask only if it unblocks the answer. Otherwise leave both question and addressed_to empty."
            audience.extend(["user", "all", ""])
        fields["question"] = dict(type="string", description=hint)
        fields["addressed_to"] = dict(type="string", enum=audience)

    def decode(args, retrieval):
        if (args.keys() != fields.keys() or type(args["endorse_response"]) is not bool
                or any(not isinstance(args[k], str) for k in fields if k != "endorse_response")):
            raise InvalidAnswer("Use only the requested dialogue reply fields")
        try:
            nodes = [
                ArgumentNode("t1", "thesis", "dialogue", args["response"]),
                ArgumentNode("p1", "premise", "dialogue", args["point"]),
            ]
            if "question" in fields:
                question, addressee = args["question"].strip(), args["addressed_to"]
                if addressee not in audience or bool(question) != bool(addressee):
                    raise ValueError("Supply a question and its allowed addressee together")
                if question:
                    nodes.append(AddressedQuestion("q1", "question", "dialogue", question,
                                                   addressed_to=addressee))
            argument = Argument(nodes, [Inference("i1", ("p1",), "t1", args["reason"])])
            return StructuredAnswer("", "", "", (), argument, (reading.focus_ref,),
                                    ("t1",) if args["endorse_response"] else ())
        except ValueError as exc:
            raise InvalidAnswer(str(exc)) from exc

    spec = replace(registry.named("answer"), requires=frozenset(), corpus_tool=False,
                   description=f"Perform {act.value} on the selected peer point. One sentence per text field.",
                   properties=lambda state: fields, decode=decode)
    return ToolRegistry([spec])
