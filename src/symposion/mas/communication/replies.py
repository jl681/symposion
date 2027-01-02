"""Produce a single conversational move and keep its public argument addressable."""

from dataclasses import replace

from symposion.agent.actions import StructuredAnswer
from symposion.agent.tools import InvalidAnswer, ToolRegistry
from symposion.domain.argument import AddressedQuestion, Argument, ArgumentNode, Inference
from symposion.domain.response_graph import DialogueMove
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


def _questions(values, schema):
    if not isinstance(values, list) or not schema["minItems"] <= len(values) <= schema["maxItems"]:
        raise ValueError("Invalid question count for this dialogue act")
    if not values:
        return []
    item, = values
    audience = schema["items"]["properties"]["addressed_to"]["enum"]
    if (not isinstance(item, dict) or set(item) != {"text", "addressed_to"}
            or item["addressed_to"] not in audience or not isinstance(item["text"], str)
            or not item["text"].strip()):
        raise ValueError("Supply a question and its allowed addressee together")
    if "$revision" in item["text"]:
        raise ValueError("Invalid $revision reference")
    return [AddressedQuestion("q1", "question", "dialogue", **item)]


def reply_tools(registry, reading, target, act, *, relaxed=False):
    """Use the existing metered answer handler. The model supplies no IDs or citations."""
    statement, reason = FIELDS[act]
    fields = {
        "point": dict(type="string", description="Name the peer and restate their selected point with its conditions."),
        "response": dict(type="string", description=statement),
        "reason": dict(type="string", description=reason),
        "endorse_response": dict(type="boolean", description="True only if you endorse your response as a claim in full."),
    }
    if relaxed:
        del fields["endorse_response"]
    if act != DialogueAct.ACCEPT_ANSWER:
        audience = [target.sender_id]
        hint = "Ask the peer for the missing support."
        if act == DialogueAct.CLARIFY:
            hint = "Ask one precise question to distinguish the readings."
            if not reading.focuses_question(target):
                audience.extend(["user", "all"])
        elif act == DialogueAct.DEFER:
            hint = "Ask only if it unblocks the answer. Otherwise use []."
            audience.extend(["user", "all"])
        fields["questions"] = dict(
            type="array", description=hint, minItems=0 if act == DialogueAct.DEFER else 1, maxItems=1,
            items=dict(type="object", additionalProperties=False, required=["text", "addressed_to"],
                       properties=dict(text=dict(type="string"), addressed_to=dict(type="string", enum=audience))))

    def decode(args, retrieval):
        for field in ("questions", "endorse_response"):
            if field in fields and args.keys() == fields.keys() - {field}:
                raise InvalidAnswer("Use only the requested dialogue reply fields", repair=field)
        if args.keys() != fields.keys() or any(not isinstance(args[k], str) for k in ("point", "response", "reason")):
            raise InvalidAnswer("Use only the requested dialogue reply fields")
        if not relaxed and type(args["endorse_response"]) is not bool:
            raise InvalidAnswer("Expected a boolean endorse_response decision", repair="endorse_response")
        if any("$revision" in v for v in args.values() if isinstance(v, str)):
            raise InvalidAnswer("Invalid $revision reference")
        try:
            questions = _questions(args["questions"], fields["questions"]) if "questions" in fields else []
        except ValueError as exc:
            raise InvalidAnswer(str(exc), repair="questions") from exc
        try:
            if relaxed:
                move = ArgumentNode("m1", "move", "dialogue", args["response"])
                argument = DialogueMove((move, *questions), (), args["point"], args["reason"])
                return StructuredAnswer("", "", "", (), argument, (reading.focus_ref,))
            nodes = [
                ArgumentNode("t1", "thesis", "dialogue", args["response"]),
                ArgumentNode("p1", "premise", "dialogue", args["point"]),
                *questions,
            ]
            argument = Argument(nodes, [Inference("i1", ("p1",), "t1", args["reason"])])
            return StructuredAnswer("", "", "", (), argument, (reading.focus_ref,),
                                    ("t1",) if args["endorse_response"] else ())
        except ValueError as exc:
            raise InvalidAnswer(str(exc)) from exc

    spec = replace(registry.named("answer"), requires=frozenset(), corpus_tool=False,
                   description=f"Perform {act.value} on the selected peer point. One sentence per text field.",
                   properties=lambda state: fields, decode=decode)
    return ToolRegistry([spec])
