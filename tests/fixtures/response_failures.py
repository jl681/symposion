"""Synthetic tool calls for the 02.11.5.3 failure paths. No saved model text is needed."""

from tests.fixtures.debates import choose, draft_args, summary
from tests.fixtures.model import complete
from tests.fixtures.responses import response


REVISION = "Pain need not prevent happiness while the capacity for choice remains."


def _answer(passage, fault, *, scope=None, latent_revision=False):
    args = draft_args("$revision", passage, None, endorse=True)
    premise, thesis = args["draft"]
    if fault == "answer_json":
        call = response("answer", **args)
        call["choices"][0]["message"]["tool_calls"][0]["function"]["arguments"] = '{"draft": [}'
        return call
    if fault == "output_limit":
        call = response("answer", **args)
        call["choices"][0]["finish_reason"] = "length"
        return call
    if fault == "answer_fields":
        del args["draft"]
    elif fault == "graph_schema":
        del thesis["support"]
    elif fault == "graph":
        thesis["support"][0]["premises"] = [2]
    elif fault == "question_address":
        premise["addressed_to"] = "epicurus"
    elif fault == "revision_binding":
        thesis["text"] = "Pain can never prevent happiness."
    elif fault == "endorsement":
        premise["endorse"] = True
    elif fault == "peer_focus":
        args["target_refs"] = ["i1"]
    elif fault == "citation":
        premise["citations"] = ["unread_passage"]
    elif fault is not None:
        raise ValueError(f"Unknown fixture fault: {fault}")
    if latent_revision:
        # Correct support can expose a second error in the unchanged thesis.
        thesis["text"] = "The required public statement is missing."
    if scope == "claim":
        return response("answer", claim=premise)
    if scope == "support":
        return response("answer", support=thesis["support"])
    if scope == "endorse":
        return response("answer", endorse=premise.get("endorse", False))
    if scope == "draft":
        return response("answer", draft=args["draft"])
    return response("answer", **args)


def scripted_response(passage, first=None, retry=None):
    """Change only the first response by Epictetus. Other turns use the normal local fixture."""
    search = response("search", query="pain")
    read = response("read", passage_id=passage)
    calls = [summary(), response("revise_belief", belief_id="1-epictetus/t1", operation="narrow",
                                 statement=REVISION, reason="Private revision reason"),
             choose("distinguish"), search, read]
    if first == "peer_understanding":
        calls = [summary("t1"), summary("t1")]
    elif first == "no_read":
        calls[-1:] = [search, search]
    elif first == "missing_endorsements":
        draft = draft_args("$revision", passage, None)
        premise, thesis = draft["draft"]
        premise["basis"] = "interpretation"
        del thesis["endorse"]
        if retry in ("disconnected", "reconnect"):
            condition = dict(premise, text="Choice may remain possible in pain.", endorse=False)
            draft["draft"].insert(1, condition)
            support = thesis["support"]
            if retry == "reconnect":
                support = [dict(premises=[1, 2], warrant="The condition limits the claim to available choices.")]
            patch = response("answer", draft=[dict(premise, endorse=False), condition,
                                              dict(thesis, endorse=True, support=support)])
        else:
            patch = response("answer", endorsements=dict(claim_1=False, claim_2=True))
        calls.extend([response("answer", **draft), patch])
    elif first in ("repeated_search", "repeated_read"):
        # The first rejected search uses the only retrieval replan.
        calls.extend([search, read if first == "repeated_read" else search])
        if retry == "decline":
            calls.append(response("answer", draft=[], questions=[]))
        elif retry == "missing_question":
            draft = draft_args("$revision", passage, None, endorse=True, include_question=False)
            calls.extend([response("answer", **draft), response("answer", questions=[])])
        elif retry == "repair_support":
            calls.extend([_answer(passage, "graph"), _answer(passage, None, scope="support")])
        else:
            calls.append(_answer(passage, None))
    else:
        calls.append(_answer(passage, first, latent_revision=first == "graph" and retry == "revision_binding"))
        if first and first != "output_limit":
            scope = {"graph": "support", "graph_schema": "support", "question_address": "claim",
                     "revision_binding": "draft", "answer_fields": "draft", "endorsement": "endorse",
                     "citation": "claim"}.get(first)
            calls.append(_answer(passage, retry, scope=scope))

    started = False

    def respond(request):
        nonlocal started
        if request["tools"][0]["function"]["name"] == "read_peer":
            started = True
        return calls.pop(0) if started and calls else complete(request)

    return respond
