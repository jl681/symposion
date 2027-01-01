"""Bounded recovery for rejected retrievals, conflicting calls and invalid answers."""

import json
import sys

from symposion.agent.tools import InvalidGraph, single_step_answer, uses_structured_answer
from symposion.agent.turn_request import STRUCTURED_GUIDANCE


def _answer_tools(request):
    return [entry for entry in request["tools"] if entry["function"]["name"] == "answer"]


class TurnRecovery:
    """Keep pending feedback and the conflict retry local to one turn."""

    def __init__(self, on_rejection=None):
        self.on_rejection = on_rejection
        self.pending = None
        self.conflict_retried = False

    def rejected(self, event):
        # The runtime owns the retrieval retry budget.
        if self.on_rejection is not None:
            self.on_rejection(event)
        if event["retry"]:
            self.pending = event
            print(f"Step {event['step']} rejected ({event['code']}). Replanning once.", file=sys.stderr)

    def apply_rejection(self, request, state, debate_turn):
        """Consume feedback once and report whether only an answer is allowed."""
        event = self.pending
        if event is None:
            return False
        self.pending = None
        finish = bool(debate_turn and state.read_ids and event["code"] == "repeated_read")
        if finish:
            request["tools"] = _answer_tools(request)
            next_step = "Call answer now using existing observations. Explain any evidence gap."
        else:
            next_step = "Choose one available action using the unchanged context and remaining steps."
        request["messages"][0]["content"] += (
            f"\nPrevious retrieval rejected. No tool in that decision ran. "
            f"{event['guidance']} {next_step}")
        return finish

    def retry_conflict(self, request):
        if self.conflict_retried:
            return False
        self.conflict_retried = True
        print("Conflicting calls discarded. Retrying one decision.", file=sys.stderr)
        request["messages"][0]["content"] += (
            "\nYour last response contained conflicting calls. None ran. "
            "Choose exactly ONE available tool. Gather missing evidence before answering.")
        return True


def _plain_feedback(exc, state, debate_turn, peers):
    reason = "Unread citation" if str(exc).startswith("Unread citation:") else str(exc)
    feedback = (f"\nYour answer failed validation: {reason}. "
                "Return one corrected answer using only the existing observations. "
                "Include every field. Cite only distinct passage IDs already read.")
    if debate_turn:
        feedback += (f" Allowed IDs: {json.dumps(sorted(state.read_ids))}. "
                     "Rewrite the argument to remove unsupported claims and references. "
                     "Do not simply relabel a citation.")
    if peers:
        feedback += " Give a reasoned interpretation and a nonempty clarification question."
    else:
        feedback += " Use empty strings for unnecessary clarification or application."
    return feedback


def _graph_feedback(exc, state, statement):
    feedback = (f"\nPrevious graph rejected: {exc}. Submit nodes, warrant, "
                "target_refs and endorsed_refs only. Use distinct node IDs like t1, p1, a1, q1. "
                "Endorse only your own non-textual claims in the corrected graph. Use [] if none. "
                "Give exactly one thesis and at least one supporting premise. "
                "Include only grounds that JOINTLY support the thesis in ONE step. "
                "Explain that step in warrant. Do not submit edges. "
                "Cite a read source on a supporting claim. Every textual node "
                "requires its own citation. Mark unsupported assumptions as "
                "interpretation. Do not invent evidence. "
                f"Allowed citation IDs: {json.dumps(sorted(state.read_ids))}.")
    if statement:
        feedback += (
            " For this retry, use the literal string $revision as the entire text"
            " of one interpretation or application claim (never a question)."
            " It expands to the exact public belief_revision.statement."
            " Keep a separate supporting premise and explain the inference.")
    return feedback


def correction_request(request, exc, state, registry, *, debate_turn, policy, reading, revision, decision,
                       on_correction):
    """Restrict the retry to answer and pair its schema with the matching decoder."""
    answer_tools = _answer_tools(request)
    if not answer_tools:
        raise exc
    print(f"Invalid answer: {exc}. Retrying answer once.", file=sys.stderr)
    if on_correction is not None:
        on_correction(str(exc))
    system, *context = request["messages"]
    decision_registry = registry
    if policy and policy.dialogue_only(decision, revision):
        feedback = (f"\nPrevious dialogue reply rejected: {exc}. Retry once using the same short "
                    "answer fields and peer focus. Do not submit a graph, IDs or citations.")
    elif not uses_structured_answer(registry):
        feedback = _plain_feedback(exc, state, debate_turn, policy and policy.peers)
    else:
        statement = revision.statement if revision else ""
        if isinstance(exc, InvalidGraph) or statement:
            params = answer_tools[0]["function"]["parameters"]["properties"]
            decision_registry = single_step_answer(
                registry, state, params["target_refs"], statement=statement,
                nodes_schema=params["argument"]["properties"]["nodes"])
            spec = decision_registry.named("answer")
            answer_tools = [spec.schema(state)]
            system = dict(system, content=system["content"].replace(STRUCTURED_GUIDANCE, ""))
            feedback = _graph_feedback(exc, state, statement)
        else:
            feedback = (f"\nYour structured answer failed validation: {exc}. "
                        "No tool in that decision ran. Return one corrected answer as the "
                        "argument graph using only existing observations. Keep one thesis, "
                        "unique node IDs, no id field inside inferences, "
                        "at least one inference concluding the thesis, and citations "
                        "from already read IDs. "
                        f"Allowed citation IDs: {json.dumps(sorted(state.read_ids))}.")
        feedback += (policy.correction(reading, decision) if policy else
                     " Use target_refs=[] without a peer message.")
    corrected = dict(request, tools=answer_tools, messages=[
        dict(system, content=system["content"] + feedback), *context])
    return corrected, decision_registry
