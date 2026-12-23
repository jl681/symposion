"""Parse model tool calls into validated agent actions."""

import json
import sys

from symposion.agent.actions import ActionBatch, Answer, Read, Search, StructuredAnswer
from symposion.agent.execution import compatible
from symposion.agent.tool_registry import DEFAULT_TOOLS, InvalidAnswer


class ConflictingCalls(ValueError):
    """A single decision contains incompatible tool calls."""


def parse_action(response, *, retrieval=False, trace=False, agentic=False, registry=DEFAULT_TOOLS):
    try:
        choice = response["choices"][0]
        reason = choice.get("finish_reason")
        calls = choice["message"].get("tool_calls") or []
    except (KeyError, IndexError, TypeError, AttributeError) as exc:
        raise ValueError("Missing choices[0].message in model response") from exc
    if not isinstance(calls, list):
        raise ValueError("Invalid tool_calls field: expected a list")
    summary = f"finish_reason={reason!r}, tool_calls={len(calls)}"
    if trace:
        print(f"Response: {summary}", file=sys.stderr)
    if reason not in ("tool_calls", "stop") or not calls:
        raise ValueError(f"No complete tool action ({summary})")

    actions = {spec.name: spec for spec in registry
               if agentic or spec.action in (Read, Answer, StructuredAnswer)
               or (retrieval and spec.action is Search)}
    try:
        functions = [call["function"] for call in calls]
        names = [fn["name"] for fn in functions]
    except (KeyError, TypeError) as exc:
        raise ValueError(f"Malformed tool call ({summary})") from exc
    if len(calls) > 1:
        if not all(isinstance(n, str) and n in actions for n in names):
            raise ConflictingCalls(f"Unsupported tool in batch ({summary})")
        specs = [actions[n] for n in names]
        if agentic and retrieval and compatible(specs):
            # Registry order makes execution independent of provider call order.
            calls_by_name = {fn["name"]: fn for fn in functions}
            return ActionBatch(tuple(_parse_function(calls_by_name[n], spec, retrieval)
                                     for n, spec in actions.items() if n in calls_by_name))
        if (not retrieval or any(s.terminal or not s.batch_safe for s in specs)
                or len(set(names)) > 1):
            raise ConflictingCalls(f"Expected a single action, got conflicting calls ({summary})")
        label = "/".join(dict.fromkeys(names))
        print(f"Received {len(calls)} {label} calls. Taking only the first and "
              "replanning after its result.", file=sys.stderr)
    name = names[0]
    if not isinstance(name, str) or name not in actions:
        raise ValueError(f"Unsupported tool name ({summary})")
    return _parse_function(functions[0], actions[name], retrieval)


def _parse_function(function, spec, retrieval):
    name = spec.name
    argument_error = InvalidAnswer if spec.action in (Answer, StructuredAnswer) else ValueError
    raw = function.get("arguments")
    try:
        args = json.loads(raw) if isinstance(raw, str) else raw
    except json.JSONDecodeError as exc:
        raise argument_error(f"Invalid JSON for {name} at character {exc.pos}") from exc
    if not isinstance(args, dict):
        raise argument_error(f"Expected a JSON object for {name} arguments")
    try:
        if spec.decode is not None:
            action = spec.decode(args.copy(), retrieval)
        else:
            if not all(isinstance(v, str) and v.strip() for v in args.values()):
                raise ValueError(f"Expected nonempty string fields for {name}")
            action = spec.action(**args)
    except TypeError as exc:
        raise argument_error(f"Missing or unexpected argument fields for {name}") from exc
    if type(action) is not spec.action:
        raise ValueError(f"Unexpected action type for {name}")
    return action
