"""Classify recorded speaker outcomes without copying rejected content or private decisions."""

from collections import Counter

from symposion.agent.tools.argument_draft import DRAFT_ISSUES

from ..shared.costs import ratio
from .transcript import DECISION_STAGES


RETRIEVAL_CODES = {"invalid_query", "repeated_search", "repeated_read", "undiscovered_read", "unavailable_read"}
CORRECTION_SCOPES = {"full", "draft", "claim", "support", "endorse", "endorsements", "questions", "endorse_response"}


def failure_code(error):
    """Group both bare correction reasons and final exceptions using bounded labels."""
    if error.startswith("InvalidRetrieval: "):
        code = error.split(": ", 2)[1]
        return code if code in RETRIEVAL_CODES or code == "insufficient_evidence" else "retrieval"
    category, _, message = error.partition(": ")
    if category not in ("InvalidAnswer", "InvalidGraph", "ValueError"):
        message = error
    rule = message.removeprefix("Invalid structured argument: ")
    if rule.startswith("No complete tool action (finish_reason='length',"):
        return "output_limit"
    if rule.startswith("Invalid JSON for answer at character "):
        return "answer_json"
    if rule.startswith(("Return only the requested repair field", "Expected draft, endorsed_positions", "Expected draft, questions",
                        "Expected argument, target_refs", "Expected argument and endorsed_refs",
                        "Expected nodes, warrant", "Missing or unexpected argument",
                        "Expected a JSON object for answer", "Use only the requested dialogue reply fields")):
        return "answer_fields"
    if rule.startswith(("Expected a list of draft nodes", "Invalid draft node fields", "Invalid draft support fields",
                        "Expected argument with nodes", "Expected argument nodes", "Invalid argument node fields",
                        "Invalid inference fields", "Invalid node role or basis")):
        return "graph_schema"
    if rule.startswith(("Only a question can have", "Each question requires", "Expected a question addressee",
                        "Expected a list of draft questions", "Invalid draft question fields",
                        "Invalid question count for this dialogue act", "Include a focused question in the questions list",
                        "Put questions in the separate questions list", "Request evidence from the selected peer",
                        "Question addressed_to", "Address a clarification question", "Supply a question and")):
        return "question_address"
    if rule.startswith(("Invalid draft endorsement positions", "Endorse only", "Endorse each",
                        "Expected a boolean endorse", "Expected one valid stance", "Questions cannot be endorsed",
                        "Duplicate IDs in endorsed_refs", "Expected a list for endorsed_refs",
                        "Invalid argument ID in endorsed_refs")):
        return "endorsement"
    if rule.startswith(("Copy belief_revision.statement", "Use $revision or the exact belief_revision.statement",
                        "Use $revision with a boolean endorsement decision", "Invalid $revision reference")):
        return "revision_binding"
    if rule.startswith(("Unread citation", "Invalid citation", "Textual nodes require", "Duplicate citations",
                        "Inline passage IDs", "Argument requires at least one citation")):
        return "citation"
    if rule.startswith(("Respond to the selected peer", "Unknown target reference", "Invalid target reference",
                        "Expected target_refs", "A structured response must target")):
        return "peer_focus"
    if rule.startswith(("Draft premises", "Draft support", "An inference cannot", "Questions cannot be used",
                        "The thesis cannot", "The thesis must", "Argument inferences", "Unknown premise", "Unknown conclusion",
                        "Node ")) or rule != message or category == "InvalidGraph":
        return "graph"
    if category == "ConflictingCalls":
        return "conflicting_calls"
    return "other"


def _terminal(result):
    if not result["error"]:
        return None, None
    metrics = result["metrics"]
    for stage in DECISION_STAGES:
        if metrics.get(stage, {}).get("valid") is False:
            return stage, "request_error" if metrics[stage]["request_errors"] else stage
    error = result["error"]
    if error.startswith("InvalidRetrieval: "):
        return "retrieval", failure_code(error)
    if metrics["request_errors"]:
        return "request", "request_error"
    stage = "answer" if metrics["first_pass_valid"] is not None else "decision"
    return stage, failure_code(error)


def _endorsement_rule(reason):
    if reason.endswith("Endorse only non-textual claim nodes in this answer"):
        return "ineligible_claim"
    if reason.endswith(("Expected a boolean endorse decision on every draft claim",
                        "Expected a boolean endorse decision on each interpretation or application")):
        return "invalid_boolean"
    return "other"


def diagnose(row, attempt, *, trial_id, policy):
    """One original speaker turn. A valid answer can be withheld by its peer's failure."""
    result = row["result"]
    metrics = result["metrics"]
    reasons = metrics["correction_reasons"]
    scope = metrics.get("correction_scope")
    issues = metrics.get("draft_issues")
    if "draft_issues" in metrics and (
            not reasons or not isinstance(issues, dict) or not issues or issues.keys() - DRAFT_ISSUES
            or any(type(n) is not int or n < 1 for n in issues.values())):
        raise ValueError("Invalid draft diagnostics")
    if "correction_scope" in metrics and (
            not reasons or not isinstance(scope, str) or scope not in CORRECTION_SCOPES):
        raise ValueError("Invalid answer correction scope")
    accepted = not attempt["failed"]
    first_pass = not reasons if accepted or reasons else None
    recovered = accepted if reasons else None
    if (not isinstance(reasons, list) or len(reasons) > 1 or len(reasons) != attempt["corrections"]
            or any(not isinstance(reason, str) or not reason for reason in reasons)
            or (result["answer"] is not None) != accepted
            or metrics["first_pass_valid"] is not first_pass or metrics["recovered"] is not recovered):
        raise ValueError("Inconsistent structured answer diagnostics")
    codes = metrics.get("rejection_codes")
    if codes is not None and (not isinstance(codes, list) or len(codes) != attempt["rejections"]
                              or any(code not in RETRIEVAL_CODES for code in codes)):
        raise ValueError("Invalid retrieval rejection codes")
    trigger = metrics.get("retrieval_recovery")
    closing_calls = metrics.get("retrieval_recovery_calls")
    if "retrieval_recovery" in metrics and (
            trigger not in ("repeated_search", "repeated_read") or not codes or len(codes) != 2
            or codes[-1] != trigger or "read" not in attempt["actions"]):
        raise ValueError("Invalid retrieval recovery trigger")
    if trigger or "retrieval_recovery_calls" in metrics:
        if (not trigger or type(closing_calls) is not int or closing_calls > metrics["llm_calls"]
                or not int(accepted) + len(reasons) <= closing_calls <= 1 + len(reasons)):
            raise ValueError("Invalid retrieval recovery call count")
    revision = result.get("revision")
    if revision is not None and not isinstance(revision["statement"], str):
        raise ValueError("Invalid revision statement")
    statement = bool(revision["statement"].strip()) if revision is not None else None
    stage, final = _terminal(result)
    if final == "insufficient_evidence" and (not trigger or closing_calls != 1 or reasons):
        raise ValueError("Invalid retrieval recovery decline")
    first = failure_code(reasons[0]) if reasons else None
    return dict(trial_id=trial_id, policy=policy, round_id=attempt["round_id"], speaker=attempt["speaker"],
                stage=attempt["stage"], committed=attempt["committed"], has_revision_statement=statement,
                first_pass_valid=first_pass, recovered=recovered, correction_scope=scope,
                first_error=first, final_error=final,
                first_endorsement_rule=_endorsement_rule(reasons[0]) if first == "endorsement" else None,
                final_endorsement_rule=_endorsement_rule(result["error"]) if final == "endorsement" else None,
                failure_stage=stage, rejection_count=attempt["rejections"], rejection_codes=codes,
                retrieval_recovery=trigger, retrieval_recovery_calls=closing_calls,
                **({"draft_issues": issues} if issues else {}))


def issue_counts(rows):
    """A draft can have multiple affected claims and more than one kind of fault."""
    issues = [r["draft_issues"] for r in rows if r.get("draft_issues")]
    claims = Counter()
    for counts in issues:
        claims.update(counts)
    return dict(affected_drafts=dict(Counter(k for counts in issues for k in counts)),
                affected_claims=dict(claims),
                decision_and_disconnected=sum("disconnected" in counts and len(counts) > 1 for counts in issues))


def rates(rows):
    """The denominator for answer validity excludes failures before answer validation."""
    attempts = sum(r["first_pass_valid"] is not None for r in rows)
    first = sum(r["first_pass_valid"] is True for r in rows)
    corrected = attempts - first
    recovered = sum(r["recovered"] is True for r in rows)
    valid = first + recovered
    committed = sum(r["committed"] for r in rows)
    return dict(turns=len(rows), before_answer=len(rows) - attempts, answer_attempts=attempts,
                first_pass_valid=first, first_pass_rate=ratio(first, attempts),
                corrections=corrected, recovered=recovered, recovery_rate=ratio(recovered, corrected),
                failed_after_correction=corrected - recovered, valid=valid, valid_rate=ratio(valid, attempts),
                committed=committed, valid_uncommitted=valid - committed)


def summarize(rows):
    retries = Counter((r["first_error"], r["final_error"]) for r in rows if r["first_error"])
    scopes = sorted({r["correction_scope"] for r in rows if r["correction_scope"]})
    summary = dict(**rates(rows),
                changed_error_after_correction=sum(n for (a, b), n in retries.items()
                                                   if b and a != b and "other" not in (a, b)),
                first_errors=dict(Counter(r["first_error"] for r in rows if r["first_error"])),
                final_errors=dict(Counter(r["final_error"] for r in rows if r["final_error"])),
                failed_by_stage=dict(Counter(r["failure_stage"] for r in rows if r["failure_stage"])),
                transitions=[dict(first_error=first, final_error=final, count=n)
                             for (first, final), n in retries.items()])
    if any(r.get("draft_issues") for r in rows):
        summary["draft_issues"] = issue_counts(rows)
    if scopes:
        summary["by_correction_scope"] = {
            scope: rates([r for r in rows if r["correction_scope"] == scope]) for scope in scopes
        }
    closing = [row for row in rows if row["retrieval_recovery"]]
    if closing:
        summary["retrieval_recovery"] = dict(
            attempts=len(closing), triggers=dict(Counter(row["retrieval_recovery"] for row in closing)),
            llm_calls=sum(row["retrieval_recovery_calls"] for row in closing),
            valid=sum(row["final_error"] is None for row in closing),
            declined=sum(row["final_error"] == "insufficient_evidence" for row in closing),
            committed=sum(row["committed"] for row in closing),
            corrections=sum(row["first_pass_valid"] is False for row in closing))
    return summary
