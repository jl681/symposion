"""Restrict a single answer retry to the unit selected by a local validator."""

import json
from copy import deepcopy
from dataclasses import replace

from symposion.domain.argument import PASSAGE_ID

from .argument_draft import STANCES, InvalidGraph
from .registry import InvalidAnswer, ToolRegistry


def _evidence_target(args, read_ids):
    """An evidence repair may need new wording and a fresh endorsement of that claim."""
    claims, questions = args["draft"], args["questions"]
    cited = {key.strip() for node in claims + questions for key in node["citations"]}

    def unsupported(node):
        texts = [node["text"], *(reason["warrant"] for reason in node.get("support", ()))]
        return (any(key.strip() not in read_ids for key in node["citations"])
                or any(key not in cited for text in texts for key in PASSAGE_ID.findall(text)))

    positions = [i for i, node in enumerate(claims, 1) if unsupported(node)]
    if any(unsupported(node) for node in questions):
        return (None, None) if positions else ("questions", None)
    if len(positions) == 1:
        return "claim", positions[0]
    return "draft", None


def _set_decision(claim, value):
    if "stance" not in claim:
        claim["endorse"] = value
        return
    # Duplicate endorsements can require a decision-only patch on a known basis.
    if type(value) is not bool:
        raise InvalidAnswer("Expected a boolean endorse decision")
    basis, _ = STANCES[claim["stance"]]
    claim["stance"] = ("endorse_" if value else "consider_") + basis


def _replacement(args, field, position, value, positions):
    """The model never supplies a path, index or merge operation."""
    merged = deepcopy(args)
    if field == "endorsements":
        if not isinstance(value, dict) or set(value) != {f"claim_{n}" for n in positions}:
            raise InvalidAnswer("Return only the requested repair field")
        for n in positions:
            _set_decision(merged["draft"][n - 1], value[f"claim_{n}"])
    elif position is None:
        merged[field] = value
    elif field == "claim":
        merged["draft"][position - 1] = value
    elif field == "endorse":
        _set_decision(merged["draft"][position - 1], value)
    else:
        merged["draft"][position - 1][field] = value
    return merged


def _decision_schema(claim):
    if claim.get("basis") == "textual":
        return dict(type="boolean", enum=[False], description="Return false to withdraw this textual endorsement.")
    return dict(type="boolean", description="True only if you accept the entire claim. Endorse each claim once at most.")


def _claim_schema(fields, field, position):
    """Reuse the speaker's actual evidence choices and restrict references to earlier claims."""
    item = deepcopy(fields["draft"]["items"])
    for branch in item.get("anyOf", [item]):
        support = branch["properties"]["support"]
        if position == 1:
            support["maxItems"] = 0
        else:
            premises = support["items"]["properties"]["premises"]
            premises["items"]["maximum"] = position - 1
            premises["minItems"] = 1
        if field == "support":
            return support
    return item


def _joint_draft_feedback(exc):
    """A decision patch cannot change links, and a support patch cannot change decisions."""
    if not isinstance(exc, InvalidGraph):
        return ""
    if exc.claim_graph_error:
        positions = ", ".join(map(str, exc.positions or (exc.position,)))
        return (f"Review endorsement decisions at original draft positions {positions} (count from 1). "
                f"Also fix the claim graph. {exc.claim_graph_error}.")
    if exc.repair == "support" and exc.draft_issues.keys() & {
            "missing_decision", "invalid_decision_type", "ineligible_decision"}:
        return (f"Repair support at original draft position {exc.position} (count from 1). "
                "Also fix invalid or missing endorsement decisions.")
    return ""


def targeted_repair(exc, response, fields, original, state):
    """Return a patch-only tool and private retry data, or None for a complete resubmission."""
    field, position = exc.repair, exc.position
    if not field:
        return None
    # A located validation error is only raised after parsing a single answer object.
    raw = response["choices"][0]["message"]["tool_calls"][0]["function"]["arguments"]
    args = json.loads(raw) if isinstance(raw, str) else deepcopy(raw)
    feedback = _joint_draft_feedback(exc)
    if feedback:
        field, position = "draft", None
    elif field == "evidence" and "draft" in fields:
        field, position = _evidence_target(args, state.read_ids)
    positions = ()
    if field == "endorsements":
        positions = exc.positions
        flags = {f"claim_{n}": _decision_schema(args["draft"][n - 1]) for n in positions}
        schema = dict(type="object", properties=flags, required=list(flags), additionalProperties=False)
    elif field == "endorse":
        schema = _decision_schema(args["draft"][position - 1])
    elif position is not None:
        schema = _claim_schema(fields, field, position)
    elif field in ("draft", "questions", "endorse_response") and field in fields:
        schema = fields[field]
    else:
        return None

    def decode(patch, retrieval):
        if set(patch) != {field}:
            raise InvalidAnswer("Return only the requested repair field")
        merged = _replacement(args, field, position, patch[field], positions)
        return original.decode(merged, retrieval)

    data = dict(field=field, previous=args)
    description = f"Replace only {field}"
    if feedback:
        description += (f". {feedback} Each retained premise or assumption must support the single thesis "
                        "directly or indirectly. Use only earlier premises and current readings. "
                        "Preserve valid commitments")
    elif positions:
        data["claim_positions"] = positions
        description += " for the listed draft positions (count from 1). Return false for each textual report"
    elif position is not None:
        data["claim_position"] = position
        description += f" at draft position {position} (count from 1)"
    spec = replace(original, properties=lambda state: {field: schema}, decode=decode,
                   description=description + ". The runtime keeps the remaining fields.")
    return ToolRegistry([spec]), data
