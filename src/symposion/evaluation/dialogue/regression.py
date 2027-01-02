"""Compare the same scheduled discussions across two response contracts, offline."""

from collections import Counter

from ..shared.costs import ratio, totals
from .dataset import POLICIES
from .diagnostics import rates, summarize


TARGETS = {"first_pass_rate": 0.85, "valid_rate": 0.95, "completion_rate": 0.80}


def _volume(trials):
    statuses = Counter(t["status"] for t in trials)
    attempted = statuses["completed"] + statuses["agent_failure"]
    return dict(planned=len(trials), missing=statuses["missing"], blocked=statuses["blocked_opening"],
                attempted=attempted, completed=statuses["completed"],
                completion_rate=ratio(statuses["completed"], attempted))


def _cost(records, turns):
    usage = totals(records)
    return dict(usage=usage, calls_per_turn=ratio(usage["llm_calls"], len(turns)),
                tokens_per_turn=ratio(usage["tokens"], len(turns)),
                tokens_per_commit=ratio(usage["tokens"], sum(t["committed"] for t in turns)))


def _summary(run):
    replies = [t for t in run.turns if t["stage"] == "response"]
    trials = list(run.trials.values())
    by_round = {}
    for n in (2, 3):
        turns = [r for r in replies if r["round_id"] == n]
        records = [t["rounds"][str(n)] for t in trials if str(n) in t.get("rounds", {})]
        by_round[str(n)] = dict(**rates(turns), **_cost(records, turns))
    return dict(digest=run.digest, contract=run.manifest.get("response_contract", "original"),
                **({"repair_policy": run.manifest["repair_policy"]} if "repair_policy" in run.manifest else {}),
                debates=_volume(trials), responses=summarize(replies), by_round=by_round,
                endorsement_rules={stage: dict(Counter(t[stage + "_endorsement_rule"] for t in replies
                                                       if t[stage + "_error"] == "endorsement"))
                                   for stage in ("first", "final")},
                by_policy={p: _volume([t for key, t in run.trials.items() if key.endswith("-" + p)])
                           for p in POLICIES},
                **_cost([t["usage"] for t in trials if "usage" in t], replies))


def _delta(previous, current):
    return current - previous if None not in (previous, current) else None


def _compare_trial(key, old, new):
    pair = dict(trial_id=key, policy=key.split("-")[-1], baseline=old, candidate=new)
    if "usage" not in old or "usage" not in new:
        return dict(pair, outcome="unpaired")
    if old["status"] == new["status"]:
        outcome = "both_completed" if old["status"] == "completed" else "both_failed"
    else:
        outcome = "gained" if new["status"] == "completed" else "lost"
    return dict(pair, outcome=outcome,
                delta={k: _delta(old["usage"][k], new["usage"][k]) for k in ("llm_calls", "tokens")})


def compare(baseline, candidate):
    """Keep unfinished slots visible. An interrupted batch cannot pass the targets."""
    fields = ("experiment", "dataset_digest", "settings", "policies", "openings", "profiles", "corpora")
    if (any(baseline.manifest[k] != candidate.manifest[k] for k in fields)
            or candidate.manifest.get("opening_source") != baseline.opening_source()
            or baseline.trials.keys() != candidate.trials.keys()):
        raise ValueError("Comparison requires the same pilot, model, corpora and verified baseline openings")
    pairs = [_compare_trial(k, old, candidate.trials[k]) for k, old in baseline.trials.items()]
    outcomes = Counter(t["outcome"] for t in pairs)
    before, after = _summary(baseline), _summary(candidate)
    checks = {}
    for key, minimum in TARGETS.items():
        group = "debates" if key == "completion_rate" else "responses"
        old, new = before[group][key], after[group][key]
        passed = None if after["debates"]["missing"] or new is None else new >= minimum
        checks[key] = dict(minimum=minimum, baseline=old, candidate=new, delta=_delta(old, new), passed=passed)
    # Later rounds depend on both speakers surviving the preceding rounds.
    def positions(run):
        return {(r["trial_id"], r["round_id"], r["speaker"]): r for r in run.turns if r["stage"] == "response"}

    old, new = positions(baseline), positions(candidate)
    common = sorted(old.keys() & new.keys())
    shared = dict(count=len(common), baseline_only=len(old) - len(common), candidate_only=len(new) - len(common),
                  baseline=rates([old[k] for k in common]), candidate=rates([new[k] for k in common]))
    return dict(baseline=before, candidate=after, paired_debates=dict(outcomes),
                shared_response_slots=shared, targets=checks), pairs
