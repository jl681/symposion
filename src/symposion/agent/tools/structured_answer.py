"""Decode cited drafts and the graph submissions used by earlier protocols."""

from copy import deepcopy
from dataclasses import replace
from functools import partial

from symposion.agent.actions import StructuredAnswer
from symposion.domain.argument import ARGUMENT_ROLES, Argument, ArgumentBasis, ArgumentNode, NodeRole, is_argument_id

from .answer import validate_inline_citations
from .argument_draft import STANCES, InvalidGraph, build_argument, draft_issues
from .registry import InvalidAnswer, ToolRegistry, ToolSpec


REVISION_HINT = (
    " Use $revision as the entire text of one interpretation or application claim "
    "for the proposed public statement.")


def _strict_object(properties):
    return {"type": "object", "properties": properties,
            "required": list(properties), "additionalProperties": False}


def _content_fields(state):
    return {
        "basis": {"type": "string", "enum": [b.value for b in ArgumentBasis if b is not ArgumentBasis.DIALOGUE],
                  "description": "textual quotes a source; interpretation reconstructs a view; application applies it to the question."},
        "text": {"type": "string", "description": "One self-contained sentence in the user's language."},
        "citations": {"type": "array", "items": {
            "type": "string", "enum": sorted(state.read_ids),
        }, "description": "Passage IDs read this turn; required for textual nodes."},
    }


def _target_refs():
    return {
        "type": "array", "items": {"type": "string"},
        "description": "Node or inference IDs in target_message_id addressed by this response; [] for an opening.",
    }


def _draft_properties(state, statement, *, tagged=False, relaxed=False):
    reason = _strict_object({
        "premises": {"type": "array", "items": {"type": "integer", "minimum": 1},
                     "description": "Distinct earlier draft positions that jointly support this claim. Count from 1."},
        "warrant": {"type": "string", "description": "Explain why those premises support this claim."},
    })

    def claim(*, textual=False):
        # Put the discriminator first so the speaker chooses the basis before any commitment.
        fields = _content_fields(state)
        fields["basis"] = dict(type="string", enum=["textual"] if textual else ["interpretation", "application"])
        fields["role"] = dict(type="string", enum=[r.value for r in ARGUMENT_ROLES if r is not NodeRole.QUESTION],
                              description="One thesis. Use premise for intermediate conclusions.")
        fields["support"] = dict(type="array", items=reason,
                                 description="One entry per inference. Use [] for starting points.")
        if tagged:
            del fields["basis"]
            stance = dict(type="string", enum=list(STANCES),
                          description="Report a source as textual. Endorse a claim you accept in full. "
                                      "Consider a claim without accepting it.")
            fields = dict(stance=stance, **fields)
        elif textual:
            fields["citations"]["minItems"] = 1
            if relaxed:
                fields["role"]["enum"].append("observation")
                fields["role"]["description"] += " Use observation only for background outside the reasoning."
        elif relaxed:
            fields["endorse"] = dict(anyOf=[dict(type="boolean"), dict(type="string", enum=["unknown"])],
                                     description="True accepts the claim, false withholds it, unknown leaves it open.")
        else:
            fields["endorse"] = dict(type="boolean", description="True only if you accept the entire claim.")
        if statement and not textual:
            fields["text"]["description"] += REVISION_HINT
        return _strict_object(fields)

    question = _strict_object({
        **_content_fields(state),
        "addressed_to": {"type": "string", "description": "Who should answer this question?"},
    })
    return {
        "draft": {"type": "array", "items": claim() if tagged else {"anyOf": [claim(textual=True), claim()]},
                  "description": "Claims only. Give grounds before the claims they support."},
        "questions": {"type": "array", "items": question,
                      "description": "Ask each question separately. Use [] when no question is needed."},
        "target_refs": _target_refs(),
    }


def _properties(state):
    node = _strict_object({
        "id": {"type": "string",
               "description": "Unique node ID: one lowercase letter followed by digits, e.g. t1, p1, a1, q1."},
        "role": {"type": "string", "enum": [role.value for role in ARGUMENT_ROLES],
                 "description": "Exactly one thesis; other claims are premise or assumption; question holds an open question."},
        **_content_fields(state),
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
        "target_refs": _target_refs(),
        "endorsed_refs": {
            "type": "array", "items": {"type": "string"},
            "description": "IDs of claims in your own answer you explicitly accept in full. "
                           "Exclude textual reports, hypotheses, questions and inferences. Use [] if none.",
        },
    }


def _resolve_revision(argument, statement):
    """Expand a speaker-selected claim only. Leave reasons, evidence and endorsements alone."""
    in_warrant = any("$revision" in step.warrant for step in argument.inferences)
    refs = [n for n in argument.nodes if "$revision" in n.text]
    # A single public node must identify the source of the new belief version.
    copies = [n for n in argument.nodes if n.text == statement and n.role is not NodeRole.QUESTION
              and n.basis is not ArgumentBasis.TEXTUAL]
    if any(n.role is NodeRole.QUESTION for n in refs):
        # Moving a misplaced reference to a claim may require changing both lists.
        questions_only = (not in_warrant and all(n.role is NodeRole.QUESTION for n in refs)
                          and (not statement or len(copies) == 1))
        raise InvalidAnswer("Invalid $revision reference", repair="questions" if questions_only else None)
    if in_warrant or len(refs) + len(copies) > 1:
        raise InvalidAnswer("Invalid $revision reference", repair="draft")
    if not refs:
        return argument
    node, = refs
    if (node.text != "$revision" or not statement or "$revision" in statement
            or node.basis is ArgumentBasis.TEXTUAL):
        raise InvalidAnswer("Invalid $revision reference", repair="draft")
    return replace(argument, nodes=tuple(
        replace(n, text=statement) if n is node else n for n in argument.nodes))


def _decode(args, retrieval, *, focus_ref=None, statement="", draft=False, tagged=False, relaxed=False):
    if focus_ref is not None:
        # Older clients may still echo the focus. Never silently replace a conflict.
        if "target_refs" in args and args["target_refs"] != [focus_ref]:
            raise InvalidAnswer("Respond to the selected peer reading focus")
        args = dict(args, target_refs=[focus_ref])
    if draft:
        expected = {"draft", "questions", "target_refs"}
        if args.keys() != expected:
            field = next((k for k in ("draft", "questions") if args.keys() == expected - {k}), None)
            raise InvalidAnswer("Expected draft, questions and the requested target fields", repair=field)
    elif set(args) - {"endorsed_refs"} != {"argument", "target_refs"}:
        if focus_ref is not None:
            raise InvalidAnswer("Expected argument and endorsed_refs")
        raise InvalidAnswer("Expected argument, target_refs and endorsed_refs")
    try:
        if draft:
            argument, endorsed = build_argument(args["draft"], args["questions"], tagged=tagged, relaxed=relaxed)
        else:
            argument = Argument.from_submission(args["argument"])
            endorsed = args.get("endorsed_refs", ())
    except (ValueError, TypeError, KeyError) as exc:
        error = exc if isinstance(exc, InvalidGraph) else InvalidGraph(str(exc), repair="draft" if draft else None)
        if draft:
            error.draft_issues = draft_issues(args["draft"], tagged=tagged, relaxed=relaxed)
        if error is exc:
            raise
        raise error from exc
    argument = _resolve_revision(argument, statement)
    refs = args["target_refs"]
    if not isinstance(refs, list) or any(not is_argument_id(ref) for ref in refs):
        raise InvalidAnswer("Expected target_refs as a list of node or inference IDs")
    if len(set(refs)) != len(refs):
        raise InvalidAnswer("Duplicate IDs in target_refs")
    try:
        return StructuredAnswer(
            clarification="", interpretation="", application="",
            citations=argument.passage_ids, argument=argument,
            target_refs=tuple(refs), endorsed_refs=endorsed,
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
    try:
        _validate(state, action)
        validate_inline_citations(action.argument.render(), action.citations)
    except InvalidAnswer as exc:
        raise InvalidAnswer(str(exc), repair="evidence") from exc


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


def cited_answer_tools(registry, *, draft, focus_ref, statement, tagged=False, relaxed=False):
    """Select this turn's input format and bind a known target without changing metering."""
    def properties(state):
        fields = _draft_properties(state, statement, tagged=tagged, relaxed=relaxed) if draft else _properties(state)
        if focus_ref is not None:
            del fields["target_refs"]
        if statement and not draft:
            node = fields["argument"]["properties"]["nodes"]["items"]
            node["properties"]["text"]["description"] += REVISION_HINT
        return fields

    original = registry.named("answer")
    description = ("Submit an ordered argument draft with cited evidence and explicit support."
                   if draft else "Submit a cited argument graph addressing the selected peer focus.")
    bound = replace(original, description=description, properties=properties,
                    decode=partial(_decode, focus_ref=focus_ref, statement=statement, draft=draft,
                                   tagged=tagged, relaxed=relaxed))
    return ToolRegistry(bound if spec is original else spec for spec in registry)


def _decode_single_step(args, retrieval, *, decode):
    if (set(args) - {"endorsed_refs", "target_refs"} != {"nodes", "warrant"}
            or not isinstance(args["nodes"], list)):
        raise InvalidAnswer("Expected nodes, warrant and the requested reference fields for one inference")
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
    step = dict(premises=grounds, conclusion=theses[0], warrant=args.pop("warrant"))
    args["argument"] = dict(nodes=args.pop("nodes"), inferences=[step])
    return decode(args, retrieval)


def single_step_answer(registry, state, target_schema, *, statement="", nodes_schema=None):
    """Limit graph repair to one jointly supported thesis, retaining peer constraints."""
    properties = _properties(state)
    nodes = deepcopy(nodes_schema) if nodes_schema is not None else properties["argument"]["properties"]["nodes"]
    original = registry.named("answer")
    decode = original.decode
    description = "All premises and assumptions jointly support the thesis. Questions stay separate."
    fields = dict(nodes=nodes, warrant={"type": "string", "description": description})
    if target_schema is not None:
        fields["target_refs"] = target_schema
        if statement:
            # Legacy frozen requests only offered the shorthand on correction.
            nodes["items"]["properties"]["text"]["description"] += REVISION_HINT
            decode = partial(_decode, statement=statement)
    fields["endorsed_refs"] = properties["endorsed_refs"]
    spec = replace(original, description=description,
                   properties=lambda state: fields, decode=partial(_decode_single_step, decode=decode))
    return ToolRegistry([spec])
