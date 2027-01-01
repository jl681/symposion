"""Publications and model responses for debates with peer questions."""

import json

from symposion.domain.argument import Argument
from symposion.mas.communication.messages import DebateMessage
from tests.fixtures.arguments import graph
from tests.fixtures.debates import choose, summary
from tests.fixtures.model import complete
from tests.fixtures.responses import response


def publication(sender, recipients, *, questions=(), target=None, act=None):
    data = graph(question=False)
    nodes = list(data["nodes"])
    for key, audience in questions:
        node = dict(id=key, role="question", basis="application", text="Why?", citations=[])
        if audience:
            node["addressed_to"] = audience
        nodes.append(node)
    argument = Argument.from_dict(dict(data, nodes=nodes))
    n = target[0].round_id + 1 if target else 1
    kind = "opening" if not target else ("response" if act else "objection")
    return DebateMessage(
        f"{n}-{sender}", n, sender, recipients, kind, argument.render(),
        argument=argument, passage_ids=argument.passage_ids, act=act,
        target_message_id=target[0].id if target else None,
        target_refs=(target[1],) if target else ())


def focus_question(request, *, follow_up=True):
    """Prefer q1 when available and return to the premise after a complete answer."""
    name = request["tools"][0]["function"]["name"]
    context = json.loads(request["messages"][-1]["content"])
    if name == "read_peer":
        has_question = any(n["id"] == "q1" for n in context["argument"]["nodes"])
        return summary("q1" if has_question else "p1")
    if name == "select_act" and context["reading"]["focus_ref"] == "q1":
        if not follow_up and context["reading"]["reader_id"] == "epicurus":
            return choose("defer")
        return choose("answer_question")
    result = complete(request)
    fn = result["choices"][0]["message"]["tool_calls"][0]["function"]
    if fn["name"] == "answer":
        args = json.loads(fn["arguments"])
        if "point" in args:
            if "question" in args and context["dialogue_decision"]["act"] == "defer":
                args.update(question="What counts as pain?" if follow_up else "",
                            addressed_to="all" if follow_up else "")
                fn["arguments"] = json.dumps(args)
            return result
        nodes = args["argument"]["nodes"]
        question, = (node for node in nodes if node["role"] == "question")
        if args["target_refs"]:
            if context["peer_reading"]["focus_ref"] != "q1":
                return result
            args["target_refs"] = ["q1"]
            if follow_up:
                question["addressed_to"] = "all"
            else:
                nodes.remove(question)
        else:
            nodes.append(dict(question, id="q2", text="What counts as pain?", addressed_to="user"))
        fn["arguments"] = json.dumps(args)
    return result


def revisit_opening(request):
    """Defer the opening question, then choose it over a later q1."""
    name = request["tools"][0]["function"]["name"]
    context = json.loads(request["messages"][-1]["content"])
    if name == "select_target":
        opening = next(c for c in context["candidates"] if c["round_id"] == 1)
        return response("select_target", target_message_id=opening["message_id"],
                        reason="Private reason to revisit the opening.")
    if name == "select_act" and any(n["id"] == "q2" for n in context["own_previous_argument"]["nodes"]):
        return choose("defer")
    return focus_question(request)


def review_answer(request):
    """Each speaker answers q1 in R2, then the two original askers react differently."""
    name = request["tools"][0]["function"]["name"]
    context = json.loads(request["messages"][-1]["content"])
    if name == "read_peer" and context.get("peer_act") == "answer_question":
        return summary("p1")
    if name == "select_act" and context["peer_act"] == "answer_question":
        return choose("accept_answer" if context["reading"]["reader_id"] == "epictetus" else "object")
    if context.get("dialogue_decision", {}).get("act") == "accept_answer":
        result = complete(request)
        fn = result["choices"][0]["message"]["tool_calls"][0]["function"]
        if fn["name"] == "answer":
            args = json.loads(fn["arguments"])
            if "point" in args:
                return result
            nodes = args["argument"]["nodes"]
            nodes[:] = [node for node in nodes if node["role"] != "question"]
            fn["arguments"] = json.dumps(args)
        return result
    return focus_question(request)
