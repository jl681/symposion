"""Audit a structured exchange. Charge attempts separately from public round commits."""

from collections import Counter
from itertools import groupby
from math import isfinite

from symposion.domain.argument import ARGUMENT_SCHEMA_VERSION
from symposion.mas.communication.messages import decode_message, validate_questions
from symposion.mas.deliberation.termination import RELATIONS, TerminationPolicy
from symposion.mas.memory.ownership import MemoryAccess

from ..shared.costs import check_metrics, totals
from .metrics import measure


DECISION_STAGES = ("target_selection", "peer_understanding", "belief_revision", "dialogue_act")


def _usage(metrics):
    check_metrics(metrics)
    return totals([dict(input_tokens=None, output_tokens=None) | metrics])


def _attempt(row, committed):
    result = row["result"]
    metrics = result["metrics"]
    usage = _usage(metrics)
    stage = "opening" if row["round_id"] == 1 else "response"
    if metrics["stage"] != stage or metrics["agent_id"] != result["agent_id"]:
        raise ValueError("Usage does not match the speaker and stage")
    actions = metrics["actions"]
    if not isinstance(actions, list) or any(a not in ("search", "read", "answer") for a in actions):
        raise ValueError("Invalid recorded actions")
    for name in ("correction_count", "rejection_count"):
        if name in metrics and (type(metrics[name]) is not int or metrics[name] < 0):
            raise ValueError(f"Invalid {name}")
    elapsed = metrics["turn_ms"]
    if type(elapsed) not in (int, float) or not isfinite(elapsed) or elapsed < 0:
        raise ValueError("Invalid recorded turn duration")
    # Each decision stage performs at most one initial call followed by repairs.
    retries = {}
    for name in DECISION_STAGES:
        if name in metrics:
            calls = metrics[name]["llm_calls"]
            if type(calls) is not int or not 0 <= calls <= metrics["llm_calls"]:
                raise ValueError("Invalid decision call count")
            retries[name] = max(calls - 1, 0)
    return dict(round_id=row["round_id"], speaker=result["agent_id"], stage=stage,
                failed=bool(result["error"]), committed=committed, actions=actions, turn_ms=elapsed,
                corrections=metrics.get("correction_count"), rejections=metrics.get("rejection_count"),
                decision_retries=retries, usage=usage)


def _execution(attempts, progress, progress_errors, status):
    def total(key):
        values = [a[key] for a in attempts]
        return None if None in values else sum(values)

    # Nested selection, reading, revision and act meters wrap the speaker meter.
    # Only the progress evaluator has an independent cost.
    speakers = [a["usage"] for a in attempts]
    elapsed = round(total("turn_ms"), 2)
    actions = Counter(action for a in attempts for action in a["actions"])
    retries = Counter()
    for attempt in attempts:
        retries.update(attempt["decision_retries"])
    return dict(status=status, attempts=len(attempts), failures=total("failed"),
                uncommitted=sum(not a["committed"] for a in attempts),
                answer_corrections=total("corrections"), decision_rejections=total("rejections"),
                decision_retries=dict(retries),
                actions=dict(actions), turn_ms=elapsed, mean_turn_ms=round(elapsed / len(attempts), 2),
                progress_errors=progress_errors,
                speaker_usage=totals(speakers), progress_usage=totals(progress),
                total_usage=totals(speakers + progress))


def _settings(rows):
    first = rows[0]
    if (first.get("topology") != "decentralized" or first.get("protocol") != "structured"
            or first.get("dialogue_acts") is not True or not first["question"].strip()
            or first["argument_schema_version"] != ARGUMENT_SCHEMA_VERSION):
        raise ValueError("Expected a structured decentralized transcript with dialogue acts")
    fields = ("question", "provider", "topology", "protocol", "argument_schema_version", "termination_policy")
    flags = ("live", "belief_revision", "dialogue_acts", "peer_understanding", "explicit_targets", "act_responses")
    if any(any(row.get(k) != first.get(k) for k in fields)
           or any(type(row.get(k, False)) is not bool or row.get(k, False) != first.get(k, False)
                  for k in flags) for row in rows):
        raise ValueError("Mixed debate questions or protocol settings")
    if first.get("act_responses") and not first.get("explicit_targets"):
        raise ValueError("Act-aware replies require explicit targeting")
    return first


def audit_transcript(rows):
    """Accept a committed prefix plus at most one failed or incomplete final round."""
    if not rows:
        raise ValueError("Empty dialogue transcript")
    settings = _settings(rows)
    actors = tuple(r["result"]["agent_id"] for r in rows[:2])
    if len(actors) != 2 or len(set(actors)) != 2:
        raise ValueError("Expected two different opening speakers")
    explicit = settings.get("explicit_targets", False)
    policy = TerminationPolicy(**settings["termination_policy"]) if "termination_policy" in settings else None
    limit = policy.max_rounds if policy else 3
    access = MemoryAccess("evaluation", "transcript", actors, "decentralized", 1, (), explicit_targets=explicit)
    attempts, progress = [], []
    progress_errors = 0
    stop = None
    for n, group in groupby(rows, key=lambda row: row["round_id"]):
        batch = list(group)
        senders = [row["result"]["agent_id"] for row in batch]
        if (stop or type(n) is not int or n != access.next_round or n > limit or len(set(senders)) != len(batch)
                or not set(senders) <= set(actors)):
            raise ValueError("Expected consecutive rounds from the same two speakers")
        if any(row.get("termination") for row in batch[:-1]):
            raise ValueError("Only the final speaker can record round progress")
        decision = batch[-1].get("termination") or {}
        if decision.get("stop_reason") not in (None, "max_rounds", "agent_failure", *RELATIONS.values()):
            raise ValueError("Invalid debate stop reason")
        if len(batch) == 2 and bool(policy) != bool(decision):
            raise ValueError("Inconsistent round termination protocol")
        failed = any(row["result"]["error"] for row in batch) or decision.get("stop_reason") == "agent_failure"
        complete = len(batch) == 2 and not failed
        publications = []
        for row, actor in zip(batch, senders, strict=True):
            if row["inbox_ids"] != [m.id for m in access.inbox(actor)]:
                raise ValueError("Recorded inbox differs from committed delivery")
            attempts.append(_attempt(row, complete))
            if not row["message"]:
                if not row["result"]["error"]:
                    raise ValueError("Successful contribution has no publication")
                continue
            m = decode_message(row["message"])
            if (row["result"]["error"] or m.sender_id != actor or m.round_id != n
                    or m.id != f"{n}-{actor}" or m.argument is None
                    or (m.argument.dialogue_only and not settings.get("act_responses"))):
                raise ValueError("Publication conflicts with the recorded contribution")
            validate_questions(m.argument, m.recipient_ids, required=explicit)
            publications.append(m)
        if not complete:
            stop = "agent_failure" if failed else "incomplete_round"
            continue
        if settings.get("belief_revision") and any(row.get("beliefs_after") is None for row in batch):
            raise ValueError("Missing round commit for belief revision")
        access = MemoryAccess("evaluation", "transcript", actors, "decentralized", n + 1,
                              access.completed + tuple(publications), explicit_targets=explicit)
        if decision.get("metrics") is not None:
            meter = decision["metrics"]
            if meter["stage"] != "progress" or meter["agent_id"] != "orchestrator":
                raise ValueError("Invalid progress meter")
            progress.append(_usage(meter))
        if decision.get("error"):
            progress_errors += 1
        stop = decision.get("stop_reason")
    history = measure(access)
    status = stop or ("completed" if access.next_round == limit + 1 else "prefix")
    history.update(attempts=attempts, execution=_execution(attempts, progress, progress_errors, status))
    return history
