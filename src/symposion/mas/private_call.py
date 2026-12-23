import json


def decode_call(response, name):
    try:
        choice = response["choices"][0]
        calls = choice["message"]["tool_calls"]
        if (choice.get("finish_reason") not in ("stop", "tool_calls")
                or not isinstance(calls, list) or len(calls) != 1):
            raise ValueError(f"Expected one complete {name} call")
        fn = calls[0]["function"]
        if fn["name"] != name:
            raise ValueError(f"Expected {name}")
        args = fn["arguments"]
        if isinstance(args, str):
            args = json.loads(args)
    except (KeyError, IndexError, AttributeError, TypeError, json.JSONDecodeError) as exc:
        raise ValueError(f"Malformed {name} response") from exc
    return args
