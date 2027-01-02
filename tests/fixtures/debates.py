from tests.fixtures.responses import response


def opening(key, tokens):
    calls = [response("search", query="pain"), response("read", passage_id=key),
             response("answer", interpretation=f"Private interpretation of {key}",
                      clarification="What counts as happiness?", application="", citations=[key])]
    for call in calls:
        call["usage"] = dict(prompt_tokens=tokens, completion_tokens=2)
    return calls


def structured_call(text, citation, refs=(), *, include_question=True, endorsed=(),
                    question="Which premise should we examine?", premise=None, addressed_to=None):
    nodes = [
        {"id": "t1", "role": "thesis", "basis": "interpretation", "text": text,
         "citations": []},
        {"id": "p1", "role": "premise", "basis": "textual",
         "text": premise or f"Evidence from {citation}.", "citations": [citation]},
    ]
    if include_question:
        nodes.append({"id": "q1", "role": "question", "basis": "interpretation",
                      "text": question, "citations": []})
    if addressed_to is not None:
        for node in nodes:
            node["addressed_to"] = addressed_to if node["role"] == "question" else ""
    return response(
        "answer",
        argument={
            "nodes": nodes,
            "inferences": [{"premises": ["p1"], "conclusion": "t1",
                            "warrant": "The cited passage supports the thesis."}],
        },
        endorsed_refs=list(endorsed),
        **({"target_refs": list(refs)} if refs is not None else {}),
    )


def structured_turn(key, text, refs=(), tokens=4, *, endorsed=()):
    calls = [
        response("search", query="pain"),
        response("read", passage_id=key),
        structured_call(text, key, refs, endorsed=endorsed),
    ]
    for call in calls:
        call["usage"] = dict(prompt_tokens=tokens, completion_tokens=2)
    return calls


def draft_args(text, citation, refs=(), *, addressed_to="epicurus", include_question=True,
               endorse=False, premise=None, question="Which premise should we examine?"):
    nodes = [
        dict(role="premise", basis="textual", text=premise or f"Evidence from {citation}.",
             citations=[citation], support=[]),
        dict(role="thesis", basis="interpretation", text=text, citations=[], endorse=endorse,
             support=[dict(premises=[1], warrant="The cited passage supports the thesis.")]),
    ]
    questions = [dict(basis="interpretation", text=question, citations=[],
                      addressed_to=addressed_to)] if include_question else []
    args = dict(draft=nodes, questions=questions)
    if refs is not None:
        args["target_refs"] = list(refs)
    return args


def summary(ref="p1", reason="Private assessment"):
    result = response("read_peer", focus_ref=ref, thesis="Reported thesis", reason=reason,
                      qualifications="", uncertainty="")
    result["usage"] = dict(prompt_tokens=10, completion_tokens=5)
    return result


def choose(act):
    return response("select_act", act=act, reason=f"private-{act}", goal="private goal")
