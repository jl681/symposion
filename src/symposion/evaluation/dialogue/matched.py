"""Share an opening pair across three independent runs of the primary debate loop."""

from collections import Counter
from dataclasses import replace

from symposion.agent.actions import StructuredAnswer
from symposion.domain.turn import Turn
from symposion.instrumentation import Meter
from symposion.mas.communication.messages import decode_message
from symposion.mas.deliberation.targets import TargetSelection, target_candidates
from symposion.mas.failure_reason import public_failure_reason
from symposion.mas.persistence.transcript import exchange_row
from symposion.mas.runtime import OrchestrationRuntime
from symposion.mas.topology.decentralized import Contribution, run_decentralized

from ..shared.digest import json_digest
from .metrics import summarize
from .transcript import audit_transcript


def public_turn(question, message):
    answer = StructuredAnswer("", "", "", message.passage_ids, message.argument,
                              message.target_refs, message.endorsed_refs)
    return Turn(question, answer)


def _previous(client, profile, question, access, *, trace, metrics):
    """Only override selection. Peer reading and act selection keep the full inbox."""
    actor = profile.agent_id
    options = target_candidates(access, actor)
    if not options:
        raise ValueError("No eligible previous target")
    meter = Meter(client, agent_id=actor, stage="target_selection")
    metrics["target_selection"] = dict(meter.report(), candidate_count=len(options), valid=True)
    return TargetSelection(options[-1].message_id, "Latest eligible peer contribution.")


def _rows(events, question, client, act_responses):
    return [exchange_row(event, question=question, provider=client.provider, live=True,
                         structured=True, matched_rounds=False, belief_revision=True,
                         peer_understanding=True, dialogue_acts=True, explicit_targets=True,
                         act_responses=act_responses) for event in events]


def generate_openings(question, participants, client):
    runtime = OrchestrationRuntime(question, participants, client, topology="decentralized", structured=True,
                                   exchange_options=dict(explicit_targets=True, question_addressing=True))
    a, b = runtime.ids
    batch = runtime.run_round("opening", recipients={a: b, b: a}, beliefs={})
    events = [Contribution(1, result, (), message,
                           batch.beliefs_after[result.agent_id] if batch.complete else None)
              for result, message in zip(batch.results, batch.messages, strict=True)]
    return _rows(events, question, client, False)


def replay(question, participants, client, openings, policy):
    pair = [decode_message(row["message"]) for row in openings]
    frozen = [replace(p, fixed_opening=public_turn(question, m))
              for p, m in zip(participants, pair, strict=True)]
    aware = policy["response"] == "act_aware"
    events = run_decentralized(
        question, frozen, client, structured=True, question_addressing=True, explicit_targets=True,
        dialogue_acts=True, peer_understanding=True, belief_revision=True, act_responses=aware,
        replay_openings_only=True, target_selector=_previous if policy["target"] == "previous" else None)
    return _rows(events, question, client, aware)


def opening_digest(rows):
    """Exclude execution costs. Bind public content and initial private commitments."""
    return json_digest([(r["question"], r["message"], r["beliefs_after"]) for r in rows[:2]])


def _failure_reason(error):
    """Group final validation errors without exposing model text or character offsets."""
    if error.startswith("InvalidAnswer: Invalid JSON for answer at character "):
        return "Invalid JSON for answer"
    if error.startswith("ValueError: Peer reading failed after two attempts:"):
        return "Peer reading failed"
    for code in ("repeated_read", "repeated_search"):
        if error.startswith(f"InvalidRetrieval: {code}:"):
            return code
    return public_failure_reason(error)


def trial_report(block, trial, rows, expected):
    if opening_digest(rows) != expected:
        raise ValueError("Replay changed the shared opening")
    for row in rows:
        metrics = row["result"]["metrics"]
        if row["round_id"] == 1:
            if not metrics.get("replayed") or metrics["llm_calls"]:
                raise ValueError("Replay billed an opening")
        elif metrics.get("fixed_passage_ids"):
            raise ValueError("Response search was unexpectedly frozen")
        elif trial["policy"] == "A":
            if metrics.get("target_selection", {}).get("llm_calls"):
                raise ValueError("Previous-target policy called the selector")
            if row["message"] and row["message"]["target_message_id"] != row["inbox_ids"][-1]:
                raise ValueError("Previous-target policy selected an older message")
    history = audit_transcript(rows)
    metrics = [r["result"]["metrics"] for r in rows[2:]]
    failures = [dict(round_id=r["round_id"], speaker=r["result"]["agent_id"],
                     reason=_failure_reason(r["result"]["error"]))
                for r in rows[2:] if r["result"]["error"]]
    return dict(**trial, opening_id=block["opening_id"], opening_digest=expected,
                status=history["execution"]["status"], dialogue=summarize([history]),
                committed_responses=2 * (history["committed_rounds"] - 1), response_failures=failures,
                selector_attempts=sum(m["target_selection"]["llm_calls"] > 0 for m in metrics),
                act_aware_modes=dict(Counter(m["response_mode"] for m in metrics if "response_mode" in m)),
                execution=history["execution"], transcript_digest=json_digest(rows))
