"""Compare complete fixed-input debates under equal standalone token limits."""

import json
from collections import Counter
from pathlib import Path

from . import topology, topology_ablation, topology_costs, topology_fixed, topology_quality
from .reports import write_json


def _trial(trial, opening, limit):
    exchange = trial["standalone"]["tokens"]
    total = None if exchange is None else opening + exchange
    stop = trial.get("budget_stop")
    if total is None:
        status = "unknown_usage"
    elif total > limit or stop:
        status = "budget_exhausted"
    else:
        status = "completed" if trial["completed"] else "failed"
    return dict(probe=trial["probe"], iteration=trial["iteration"], topology=trial["topology"],
                transcript=trial["transcript"], limit=limit, status=status,
                original_completed=trial["completed"], failure_stage=trial["failure_stage"],
                stop=stop, opening_tokens=opening, exchange_tokens=exchange,
                standalone_tokens=total, excess_tokens=None if total is None else max(total - limit, 0),
                new_tokens=trial["total"]["tokens"])


def _group(rows):
    counts = Counter(r["status"] for r in rows)
    measured = [r for r in rows if r["standalone_tokens"] is not None]
    return dict(trials=len(rows), completed=counts["completed"],
                completion_rate=counts["completed"] / len(rows),
                budget_exhausted=counts["budget_exhausted"], failed=counts["failed"],
                unknown_usage=counts["unknown_usage"],
                mean_tokens=(sum(r["standalone_tokens"] for r in rows) / len(rows)
                             if len(measured) == len(rows) else None),
                known_excess_tokens=sum(r["excess_tokens"] for r in measured))


def _call_summary(trials):
    """Count only sent requests. The shared chair appears once per block."""
    calls = [call for t in trials for call in t["calls"]]
    totals = {}
    for kind in ("initial", "repair", "chair"):
        group = [c for c in calls if c["kind"] == kind]
        counts = [c[k] for c in group for k in ("input_tokens", "output_tokens")]
        totals[kind] = dict(calls=len(group), tokens=None if None in counts else sum(counts))
    return dict(by_kind=totals,
                over_limit_by_agent=Counter(c["agent_id"] for c in calls if c["stop"] == "over_limit"),
                blocked_authors=Counter(a for t in trials for a in t["blocked_authors"]))


def _compare(rows, pairs):
    eligible = {r["transcript"] for r in rows if r["status"] == "completed"}
    # Preserve every scheduled slot. A single useful response cannot rescue a failed debate.
    filtered = [p if p["transcript"] in eligible else
                dict(p, status="excluded_trial", delta={}, response={}, interaction={},
                     peer_target=None, response_sample_id=None) for p in pairs]
    quality = topology_quality.compare(filtered)
    return dict(complete_blocks=quality["complete_blocks"], matched=quality["matched"],
                eligible_pairs=quality["paired"], by_topology=quality["all_pairs"],
                contrasts=topology_ablation.contrasts(filtered))


def analyze(run, limits=None, *, dataset=None, judge=None):
    config = json.loads((run / "config.json").read_text(encoding="utf-8"))
    if "communication_ablation" not in config:
        raise ValueError("Expected a fixed-input communication ablation")
    if bool(dataset) != bool(judge):
        raise ValueError("Supply --dataset and --judge together")
    live_limit = config.get("token_budget")
    if live_limit is not None:
        if limits is not None and list(limits) != [live_limit]:
            raise ValueError("A stopped run can only be evaluated at its original budget")
        limits = [live_limit]
    if (not limits or any(type(n) is not int or n <= 0 for n in limits)
            or len(limits) != len(set(limits))):
        raise ValueError("Supply distinct positive --budgets for offline replay")

    costs, trials = topology_costs.analyze(run)
    blocks = topology_fixed.prepare(config)
    openings = {k: topology_ablation.opening_tokens(b) for k, b in blocks.items()}
    report = dict(mode="per_call" if live_limit else "retrospective",
                  provider=config["provider"], model=config["model"],
                  fixed_inputs_sha256=config["fixed_inputs"]["sha256"],
                  generation_usage=costs["overall"]["all_attempts"]["total"], budgets={})
    if live_limit:
        report["requests"] = _call_summary(trials)
    if judge:
        quality, pairs = topology_quality.analyze(dataset, judge, run)
        if {p["transcript"] for p in pairs} != {t["transcript"] for t in trials}:
            raise ValueError("Quality dataset and debate schedules differ")
        report["judge"] = quality["judge"]

    records = []
    for limit in limits:
        rows = [_trial(t, openings[topology_fixed.key(t)], limit) for t in trials]
        records.extend(rows)
        summary = dict(overall=_group(rows), by_topology={
            name: _group([r for r in rows if r["topology"] == name]) for name in topology.TOPOLOGIES},
            by_probe={c["id"]: _group([r for r in rows if r["probe"] == c["id"]])
                      for c in config["cases"]})
        if judge:
            summary["quality"] = _compare(rows, pairs)
        report["budgets"][str(limit)] = summary
    return report, records


def configure(parser):
    parser.add_argument("--run", type=Path, required=True, help="Fixed-input communication experiment")
    parser.add_argument("--budgets", type=int, nargs="+", help="Total tokens per debate for retrospective replay")
    parser.add_argument("--dataset", type=Path, help="Matching blinded dataset")
    parser.add_argument("--judge", type=Path, help="Matching blind grades")
    parser.add_argument("--output", type=Path, help="New directory for summary.json and trials.jsonl")
    parser.set_defaults(handler=main, parser=parser)


def main(args):
    try:
        report, rows = analyze(args.run, args.budgets, dataset=args.dataset, judge=args.judge)
        if args.output:
            args.output.mkdir(parents=True, exist_ok=False)
            write_json(args.output / "summary.json", report)
            with (args.output / "trials.jsonl").open("w", encoding="utf-8") as stream:
                for row in rows:
                    print(json.dumps(row), file=stream)
            report = {k: v["overall"] for k, v in report["budgets"].items()}
        print(json.dumps(report, indent=2))
    except (KeyError, ValueError, OSError, TypeError) as exc:
        args.parser.error(str(exc))
