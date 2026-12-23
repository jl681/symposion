import json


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
