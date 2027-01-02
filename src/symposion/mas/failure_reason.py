"""Public descriptions of terminal agent failures for the event stream."""

import re


# Only local validator messages and bounded argument IDs may appear on the wire.
_RULES = frozenset({
    'A chair assignment requires empty target_refs',
    'A message cannot target its sender',
    'A question must be the only response focus',
    'A response must target an earlier message',
    'A structured response must target a node or inference',
    'Address a clarification question to the original questioner',
    'An inference cannot conclude a premise it uses',
    'An inference cannot conclude a question',
    'An opening cannot target another message',
    'Answer view requires the same peer reading and revision',
    'Argument IDs must be unique',
    'Argument inferences must not form a cycle',
    'Argument nodes and inferences must be lists',
    'Argument requires at least one citation on a non-question node',
    'Argument requires at least one inference',
    'Argument requires at least one node',
    'Argument requires exactly one thesis',
    'Chair assignments require structured answers without peer revision',
    'Copy belief_revision.statement exactly into a non-textual claim node',
    'Corpus answers cannot submit dialogue nodes',
    'Dialogue act incompatible with the selected peer focus',
    'Draft premises must refer to earlier positions',
    'Draft support requires distinct nonempty premises',
    'Duplicate IDs in target_refs',
    'Duplicate citations',
    'Duplicate target references',
    'Each question requires addressed_to',
    'Endorse each claim only once',
    'Endorse only non-textual claim nodes in this answer',
    'Expected a boolean endorse decision on each interpretation or application',
    'Expected a boolean endorse decision on every draft claim',
    'Expected a boolean endorse_response decision',
    'Expected a claim in the selected opening',
    'Expected a list for citations',
    'Expected a list of draft nodes',
    'Expected a list of draft questions',
    'Expected a question addressee in addressed_to',
    'Expected a short dialogue reply without passage references',
    'Expected an inference object',
    'Expected argument nodes and inferences as lists',
    'Expected argument with nodes and inferences',
    'Expected argument and endorsed_refs',
    'Expected argument, target_refs and endorsed_refs',
    'Expected distinct, nonempty citations',
    'Expected draft, endorsed_positions and the requested target fields',
    'Expected draft, questions and the requested target fields',
    'Expected exactly one thesis',
    'Expected nonempty node text',
    'Expected nonempty warrant',
    'Expected nodes, warrant, target_refs and endorsed_refs for one inference',
    'Expected nodes, warrant and the requested reference fields for one inference',
    'Expected only answer during correction',
    'Expected target_refs as a list of node or inference IDs',
    'Include a focused question in clarification and explain your argument in interpretation, beyond a heading',
    'Include a focused question in the questions list',
    'Include a question node (role question) for a focused question',
    'Include exactly one focused question node',
    'Inference ID must be a lowercase letter followed by digits',
    'Inline passage IDs must also appear in citations',
    'Invalid argument node fields',
    'Invalid citation',
    'Invalid conclusion ID',
    'Invalid draft endorsement positions',
    'Invalid draft node fields',
    'Invalid draft question fields',
    'Invalid draft support fields',
    'Invalid inference fields',
    'Invalid node role or basis',
    'Invalid or inaccessible message target',
    'Invalid question count for this dialogue act',
    'Invalid revision fields',
    'Invalid $revision reference',
    'Invalid target reference',
    'Missing or invalid answer citations',
    'Node ID must be a lowercase letter followed by digits',
    'Node IDs must be unique; use a new ID for each intermediate claim',
    'Omit addressed_to for this debate protocol',
    'Only a question can have an addressee',
    'Put questions in the separate questions list',
    'Question addressed_to must name a peer, user or all',
    'Questions cannot be endorsed',
    'Questions cannot be used as inference premises',
    'Request evidence from the selected peer',
    'Respond to the selected peer reading focus',
    'Return only the requested repair field',
    'Self-critique requires empty target_refs',
    'Single-step repair requires a premise or assumption',
    'Stale revision or mismatched peer focus',
    'Structured exchange requires a target argument',
    'Supply a changed claim or explicit withdrawal',
    'Supply a question and its allowed addressee together',
    'Target a premise, assumption or inference only',
    'Target a premise, assumption, inference or eligible question only',
    'Target message has no structured argument',
    'Target references require a structured argument',
    'Textual nodes require at least one citation',
    'The thesis cannot be used as a premise',
    'The thesis must be the conclusion of an inference',
    'Unexpected answer fields',
    'Use only the requested dialogue reply fields',
    'Use $revision or the exact belief_revision.statement in one non-textual claim',
})


def public_failure_reason(error: str) -> str:
    category, _, message = error.partition(": ")
    if category == "InvalidRetrieval" and message.startswith("insufficient_evidence: "):
        return "The speaker declined to answer from the available readings"
    rule = message.removeprefix("Invalid structured argument: ")
    if category in {"InvalidAnswer", "InvalidGraph", "ValueError"}:
        if rule.startswith("Target selection failed twice:"):
            return "The model failed to select an eligible peer message after one retry"
        if rule in _RULES or re.fullmatch(
            r"Node [a-z][0-9]{1,8} does not support the thesis"
            r"|(?:Unknown premise ID: |Unknown conclusion ID: |Expected only the chair-selected node )[a-z][0-9]{1,8}"
            r"|Invalid JSON for answer at character [0-9]{1,8}"
            r"|Expected (?:nonempty |a string for )answer\.(?:interpretation|application|clarification)",
            rule,
        ):
            return rule
        if rule.startswith("Target exactly one of "):
            return "The answer must target exactly one of the assigned claims"
        if rule.startswith("Missing or unexpected argument fields for answer"):
            return "Missing or unexpected argument fields for answer"
        if rule.startswith("Unread citation:"):
            return "The answer cited a passage the agent had not read"
        if rule.startswith("No complete tool action"):
            return "The model returned no complete tool action"
    return {
        "InvalidGraph": "Invalid structured argument",
        "InvalidAnswer": "Answer validation failed",
        "ConflictingCalls": "The model returned conflicting tool calls",
    }.get(category, category if re.fullmatch(r"[A-Za-z]{1,48}", category) else "Agent failure")
