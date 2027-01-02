"""Local model responses for exercising the real CLI, API and debate request path."""

import json
from contextlib import contextmanager
from unittest.mock import Mock, patch

from symposion.models.client import ModelClient
from symposion.paths import PACKAGE
from tests.fixtures.debates import choose, draft_args, structured_call
from tests.fixtures.responses import response


CLAIM = "The scope of pain needs to be specified."


def complete(request):
    functions = {tool["function"]["name"]: tool["function"]["parameters"]["properties"]
                 for tool in request["tools"]}
    context = json.loads(request["messages"][-1]["content"])
    if "select_target" in functions:
        return response("select_target", target_message_id=context["candidates"][-1]["message_id"],
                        reason="Address the latest challenge.")
    if "read_peer" in functions:
        nodes = {node["id"]: node["text"] for node in context["argument"]["nodes"]}
        return response("read_peer", focus_ref="p1", thesis=nodes["t1"], reason=nodes["p1"],
                        qualifications="", uncertainty="Only the supplied passage is visible.")
    if "revise_belief" in functions:
        belief = functions["revise_belief"]["belief_id"]["enum"][0]
        return response("revise_belief", belief_id=belief, operation="retain",
                        statement="", reason="The premise still holds")
    if "select_act" in functions:
        return choose("clarify")
    if "assign_challenges" in functions:
        tasks = {key: dict(node=field["properties"]["node"]["enum"][0], challenge="scope")
                 for key, field in functions["assign_challenges"].items() if key != "reason"}
        return response("assign_challenges", reason="Compare the scope of the claims", **tasks)
    if "assess_progress" in functions:
        messages = context["messages"]
        repeated = messages[-1]["round"] >= 3
        return response("assess_progress", relation="shared_ambiguity" if repeated else "open",
                        reason="Repeated clarification" if repeated else "First exchange",
                        changes=[dict(kind="clarification", ref=m["id"] + "/t1", summary="Scope of pain")
                                 for m in messages[-2:]],
                        unresolved_issues=["Meaning of pain"],
                        question_refs=[m["id"] + "/q1" for m in messages[-4:]
                                       if repeated and m["round"] > 1],
                        question_for_user="Does pain mean continuous pain?" if repeated else "")
    if "point" in functions.get("answer", {}):
        fields = functions["answer"]
        args = dict(point="The peer makes a claim about pain.", response=CLAIM,
                    reason="Continuous pain might change the conclusion.",
                    endorse_response=context["round_id"] == 2)
        if "questions" in fields:
            audience = fields["questions"]["items"]["properties"]["addressed_to"]["enum"]
            args["questions"] = [dict(text="Does pain mean continuous pain?",
                                      addressed_to="user" if "user" in audience else audience[0])]
        return response("answer", **args)
    if "search" in functions and not context["searches"]:
        return response("search", query="pain")
    if not context["observations"]:
        return response("read", passage_id=context["searches"][0]["results"][0]["id"])
    key = context["observations"][0]["passage_id"]
    fields = functions["answer"]
    if "argument" not in fields and "draft" not in fields:
        return response("answer", clarification="Does pain mean continuous pain?",
                        interpretation="Consider the scope of pain.", application="", citations=[key])
    stage = context["stage"]
    focus = context.get("chair_assignment", {}).get("payload", {}).get("source_node", "p1")
    refs = (focus,) if context.get("inbox") else ()
    text = CLAIM if stage == "response" else f"Claim about {key}."
    endorse = stage == "response" and bool(refs) and context["round_id"] == 2
    node = fields["questions"]["items"] if "draft" in fields else fields["argument"]["properties"]["nodes"]["items"]
    audience = node["properties"].get("addressed_to")
    addressed_to = None
    if audience:
        addressed_to = "user" if stage == "response" else next(a for a in audience["enum"] if a)
    details = dict(refs=refs if "target_refs" in fields else None, addressed_to=addressed_to,
                   premise=context["observations"][0]["text"],
                   question=("Does pain mean continuous pain?" if stage == "response"
                             else "Which premise needs support?"))
    if "draft" in fields:
        return response("answer", **draft_args(text, key, endorse=endorse, **details))
    return structured_call(text, key, endorsed=("t1",) if endorse else (), **details)


def local_model():
    client = Mock(model="fixture")
    client.complete.side_effect = complete
    return client


@contextmanager
def provider():
    """No credentials, network calls or locally imported books in integration tests."""
    def configure(provider, model=None, *, live):
        assert live
        return ModelClient(provider, model or "fixture", "")

    def corpus(key, live):
        return PACKAGE / "data" / key

    with patch.object(ModelClient, "configure", side_effect=configure), \
            patch.object(ModelClient, "complete", side_effect=complete) as calls, \
            patch("symposion.cli.debate.corpus_path", corpus), \
            patch("symposion.web.sessions.corpus_path", corpus):
        yield calls


def debate(argv):
    from symposion.cli import main
    with provider():
        main([*argv, "--live"])
