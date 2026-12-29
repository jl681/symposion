"""Submit a prose answer supported by passages read this turn."""

import re

from symposion.domain.turn import Answer
from symposion.models.tool_schema import tool

from .registry import InvalidAnswer, ToolSpec

PASSAGE_ID = re.compile(r"(?<![a-zA-Z0-9_])[a-z][a-z0-9_]*_(?:s|p)\d+(?:_[a-z0-9]+)*(?![a-zA-Z0-9_])")


def _prose_fields():
    return {
        "clarification": {"type": "string"},
        "interpretation": {"type": "string"},
        "application": {"type": "string"},
    }


def _properties(state):
    return {
        **_prose_fields(),
        "citations": {"type": "array", "items": {
            "type": "string", "enum": sorted(state.read_ids),
        }},
    }


def single_passage_answer(state):
    return tool("answer", "Submit the final response.", {
        **_prose_fields(),
        "citation": {"type": "string", "enum": sorted(state.read_ids)},
    })


def _decode(args, retrieval):
    keys = args.pop("citations", None) if retrieval else [args.pop("citation", None)]
    for field in ("interpretation", "clarification", "application"):
        value = args.get(field)
        if not isinstance(value, str):
            raise InvalidAnswer(f"Expected a string for answer.{field}")
        if not value.strip() and (field == "interpretation" or not retrieval):
            raise InvalidAnswer(f"Expected nonempty answer.{field}")
        args[field] = value.strip()
    if not isinstance(keys, list) or not keys or not all(
        isinstance(key, str) and key.strip() for key in keys
    ):
        raise InvalidAnswer("Missing or invalid answer citations")
    if set(args) != {"interpretation", "clarification", "application"}:
        raise InvalidAnswer("Unexpected answer fields")
    return Answer(citations=tuple(keys), **args)


def validate_citations(state, keys):
    if not keys or len(set(keys)) != len(keys):
        raise InvalidAnswer("Expected distinct, nonempty citations")
    for key in keys:
        if key not in state.read_ids:
            raise InvalidAnswer(f"Unread citation: {key}")


def validate_inline_citations(prose, citations):
    if set(PASSAGE_ID.findall(prose)).difference(citations):
        raise InvalidAnswer("Inline passage IDs must also appear in citations")


def validate_debate_answer(state, action):
    """Check prose while the model still has a chance to correct its answer."""
    validate_citations(state, action.citations)
    prose = " ".join((action.interpretation, action.application, action.clarification))
    validate_inline_citations(prose, action.citations)


def _execute(state, action, context):
    validate_citations(state, action.citations)
    return action


ANSWER = ToolSpec(
    "answer", Answer, "Provide a nonempty interpretation supported by read passages. "
    "Use an empty string for clarification or application when unnecessary.",
    _properties, _execute, requires=frozenset({"evidence"}),
    terminal=True, corpus_tool=True, decode=_decode,
)
