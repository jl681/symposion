"""Submit a typed argument graph or repair it with one inference."""

from copy import deepcopy
from dataclasses import replace
from functools import partial

from symposion.agent.actions import StructuredAnswer
from symposion.domain.argument import Argument, ArgumentBasis, ArgumentNode, NodeRole, is_argument_id

from .answer import validate_inline_citations
from .registry import InvalidAnswer, ToolRegistry, ToolSpec


class InvalidGraph(InvalidAnswer):
    """A graph construction failure eligible for a single-step resubmission."""


def _strict_object(properties):
    return {"type": "object", "properties": properties,
            "required": list(properties), "additionalProperties": False}


def _properties(state):
    node = _strict_object({
        "id": {"type": "string",
               "description": "Unique node ID: one lowercase letter followed by digits, e.g. t1, p1, a1, q1."},
        "role": {"type": "string", "enum": [role.value for role in NodeRole],
                 "description": "Exactly one thesis; other claims are premise or assumption; question holds an open question."},
        "basis": {"type": "string", "enum": [b.value for b in ArgumentBasis if b is not ArgumentBasis.DIALOGUE],
                  "description": "textual quotes a source; interpretation reconstructs a view; application applies it to the question."},
        "text": {"type": "string", "description": "One self-contained sentence in the user's language."},
        "citations": {"type": "array", "items": {
            "type": "string", "enum": sorted(state.read_ids),
        }, "description": "Passage IDs read this turn; required for textual nodes."},
    })
    inference = _strict_object({
        "premises": {"type": "array", "items": {"type": "string"},
                     "description": "Nonempty distinct premise node IDs."},
        "conclusion": {"type": "string", "description": "Conclusion node ID."},
        "warrant": {"type": "string",
                    "description": "Why the premises support the conclusion."},
    })
    return {
        "argument": _strict_object({
            "nodes": {"type": "array", "items": node},
            "inferences": {"type": "array", "items": inference},
        }),
        "target_refs": {
            "type": "array", "items": {"type": "string"},
            "description": "Node or inference IDs in target_message_id addressed by this response; [] for an opening.",
        },
        "endorsed_refs": {
            "type": "array", "items": {"type": "string"},
            "description": "IDs of claims in your own answer you explicitly accept in full. "
                           "Exclude textual reports, hypotheses, questions and inferences. Use [] if none.",
        },
    }


def _decode(args, retrieval):
    if set(args) - {"endorsed_refs"} != {"argument", "target_refs"}:
        raise InvalidAnswer("Expected argument, target_refs and endorsed_refs")
    try:
        argument = Argument.from_submission(args["argument"])
    except (ValueError, TypeError, KeyError) as exc:
        raise InvalidGraph(f"Invalid structured argument: {exc}") from exc
    refs = args["target_refs"]
    if not isinstance(refs, list) or any(not is_argument_id(ref) for ref in refs):
        raise InvalidAnswer("Expected target_refs as a list of node or inference IDs")
    if len(set(refs)) != len(refs):
        raise InvalidAnswer("Duplicate IDs in target_refs")
    try:
        return StructuredAnswer(
            clarification="", interpretation="", application="",
            citations=argument.passage_ids, argument=argument,
            target_refs=tuple(refs), endorsed_refs=args.get("endorsed_refs", ()),
        )
    except ValueError as exc:
        raise InvalidAnswer(str(exc)) from exc


def _validate(state, action, context=None):
    try:
        action.argument.validate_citations(state.read_ids)
    except ValueError as exc:
        raise InvalidAnswer(str(exc)) from exc


def validate_structured_answer(state, action):
    """Check both node citations and passage IDs embedded in the rendered graph."""
    _validate(state, action)
    validate_inline_citations(action.argument.render(), action.citations)


def _execute(state, action, context):
    _validate(state, action, context)
    return action


STRUCTURED_ANSWER = ToolSpec(
    "answer", StructuredAnswer,
    "Submit the whole contribution as a typed argument graph and target references. "
    "Include one thesis, premises, assumptions or questions, and inferences with warrants. "
    "Cite only passages read this turn; textual nodes require citations.",
    _properties, _execute,
    requires=frozenset({"evidence"}), terminal=True, corpus_tool=True,
    validate=_validate, decode=_decode,
)


def _decode_single_step(args, retrieval, *, statement=""):
    if (set(args) - {"endorsed_refs"} != {"nodes", "warrant", "target_refs"}
            or not isinstance(args["nodes"], list)):
        raise InvalidAnswer("Expected nodes, warrant, target_refs and endorsed_refs for one inference")
    if statement:
        # Resolve only an explicit reference in a complete node text before validation.
        args["nodes"] = [
            dict(node, text=statement)
            if isinstance(node, dict) and node.get("text") == "$revision" else node
            for node in args["nodes"]
        ]
    try:
        nodes = [ArgumentNode.from_submission(node) for node in args["nodes"]]
    except ValueError as exc:
        raise InvalidAnswer(str(exc)) from exc
    theses = [n.id for n in nodes if n.role is NodeRole.THESIS]
    if len(theses) != 1:
        raise InvalidAnswer("Expected exactly one thesis")
    grounds = [n.id for n in nodes if n.role in (NodeRole.PREMISE, NodeRole.ASSUMPTION)]
    if not grounds:
        raise InvalidAnswer("Single-step repair requires a premise or assumption")
    step = dict(premises=grounds, conclusion=theses[0], warrant=args["warrant"])
    return _decode(
        dict(argument=dict(nodes=args["nodes"], inferences=[step]), target_refs=args["target_refs"],
             endorsed_refs=args.get("endorsed_refs", ())),
        retrieval)


def single_step_answer(registry, state, target_schema, *, statement="", nodes_schema=None):
    """Limit graph repair to one jointly supported thesis, retaining peer constraints."""
    properties = _properties(state)
    nodes = deepcopy(nodes_schema) if nodes_schema is not None else properties["argument"]["properties"]["nodes"]
    if statement:
        nodes["items"]["properties"]["text"]["description"] += (
            " Use $revision as the entire text of one non-textual claim for the proposed statement.")
    description = "All premises and assumptions jointly support the thesis. Questions stay separate."
    fields = dict(nodes=nodes, warrant={"type": "string", "description": description},
                  target_refs=target_schema, endorsed_refs=properties["endorsed_refs"])
    spec = replace(registry.named("answer"), description=description,
                   properties=lambda state: fields, decode=partial(_decode_single_step, statement=statement))
    return ToolRegistry([spec])
