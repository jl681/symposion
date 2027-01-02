import json


def evidence_scores(request):
    """Fill each evidence slot with a legal ID from the requested judge schema."""
    # A correction request appends evidence reminders after the original schema.
    schema, _ = json.JSONDecoder().raw_decode(request["messages"][0]["content"].split("JSON schema\n")[1])
    data = {}
    for key, rule in schema["properties"].items():
        refs = rule["properties"]["evidence_refs"]["properties"]
        slots = {k: v["enum"][-1 if k == "compare_to" else 0] for k, v in refs.items()}
        data[key] = dict(score=2, reason="Supported.", evidence_refs=slots)
    return data


def response(name, **args):
    return {"choices": [{"finish_reason": "tool_calls", "message": {
        "tool_calls": [{"type": "function", "function": {
            "name": name, "arguments": json.dumps(args),
        }}],
    }}]}


def replies(key):
    return [
        response("search", query="opinion"),
        response("read", passage_id=key),
        response("answer", clarification="Who decides?", interpretation="We can err.",
                 application="Allow objections.", citations=[key]),
    ]
