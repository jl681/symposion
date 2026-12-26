"""Compare answer costs and paired blind scores on frozen debate prefixes."""

import json
from collections import Counter
from math import isfinite
from pathlib import Path
from statistics import mean, median

from . import debate_memory_ablation as ablation, debate_memory_judge as judge_runs
from .costs import check_metrics, ratio, totals, validate_rates
from .reports import GROUPS, write_json


def _measure(records, rates):
    """Keep the known subtotal distinguishable from an incomplete bill."""
    reported = [m for m in records if None not in (m["input_tokens"], m["output_tokens"])]
    result = totals(records, rates)
    result["unknown_usage_records"] = len(records) - len(reported)
    if len(reported) < len(records):
        result["reported_usage"] = totals(reported, rates)
    return result


def _generation(rows, rates):
    records = [r["metrics"] for r in rows]
    failed = [r["metrics"] for r in rows if r["answer"] is None]
    answered = len(rows) - len(failed)
    total = _measure(records, rates)
    times = [m["turn_ms"] for m in records]
    return dict(trials=len(rows), answered=answered, completion_rate=ratio(answered, len(rows)),
                corrections=sum(m["correction_count"] for m in records),
                recovered=sum(r["answer"] is not None and r["metrics"]["correction_count"] > 0 for r in rows),
                mean_turn_ms=round(mean(times), 2), median_turn_ms=round(median(times), 2),
                total=total, failed_usage=totals(failed, rates),
                tokens_per_completion=ratio(total["tokens"], answered),
                cost_per_completion=ratio(total["estimated_cost"], answered))


def _judging(config, grades, attempts, rates):
    for row in attempts:
        metrics = row["metrics"]
        check_metrics(metrics)
        if metrics["llm_calls"] != 1 or metrics["request_errors"] != int(row.get("error_type") == "request"):
            raise ValueError("Expected one metered request per judge attempt")
    rejected = [r for r in attempts if "error_type" in r]
    extra = [r for r in attempts if r.get("repair") == "paired_references_v2"]
    formats = Counter(g["evidence_format"] for g in grades.values() if g["scores"])
    graded = sum(formats.values())
    total = _measure([r["metrics"] for r in attempts], rates)
    return dict(provider=config["provider"], model=config["judge_model"], policy=config["policy"],
                eligible=len(grades), graded=graded, formats=dict(formats),
                failed=sum(g["status"] == "judge_failed" for g in grades.values()),
                pending=sum(g["status"] == "pending" for g in grades.values()),
                repairs=sum("repair" in r for r in attempts), rejected_attempts=len(rejected),
                total=total, rejected_usage=totals([r["metrics"] for r in rejected], rates),
                recovery_usage=totals([r["metrics"] for r in extra], rates),
                tokens_per_grade=ratio(total["tokens"], graded),
                cost_per_grade=ratio(total["estimated_cost"], graded))


def _pairs(data, answers, grades, rates):
    """Join rotated conditions by speaker prefix and repetition, never by row position."""
    pairs = {}
    for name, row in answers.items():
        block, iteration, group = row["block"], row["iteration"], row["group"]
        spec = data["blocks"][block]
        ctx, variant = spec["prefix"]["context"], spec["variants"][group]
        m = row["metrics"]
        check_metrics(m)
        if (m["model"] != data["model"] or m["stage"] != "answer" or m["agent_id"] != ctx["agent_id"]
                or type(m["turn_ms"]) not in (int, float) or not isfinite(m["turn_ms"]) or m["turn_ms"] < 0
                or type(m["correction_count"]) is not int or m["correction_count"] != len(m["correction_reasons"])
                or (row["answer"] is not None and m["llm_calls"] != 1 + m["correction_count"])):
            raise ValueError(f"Invalid generation metrics in {name}")
        if (block, iteration) not in pairs:
            pairs[block, iteration] = dict(block=block, iteration=iteration, agent_id=ctx["agent_id"],
                                          round_id=ctx["round_id"], conditions={})
        status = "generation_failed" if row["answer"] is None else "unjudged"
        grade = grades.get(name, dict(status=status, scores=None, evidence_format=None))
        pairs[block, iteration]["conditions"][group] = dict(
            file=name, memory_items=variant["memory_items"], memory_chars=variant["memory_chars"],
            turn_ms=m["turn_ms"], corrections=m["correction_count"], usage=totals([m], rates), **grade)
    for pair in pairs.values():
        conditions = pair["conditions"]
        pair["recall_injected"] = conditions["recall"]["memory_items"] > 0
        pair["answered"] = all(c["status"] != "generation_failed" for c in conditions.values())
        pair["graded"] = all(c["status"] == "graded" for c in conditions.values())
    return list(pairs.values())


def _cost_delta(matches):
    def delta(key):
        values = [(a["usage"][key], b["usage"][key]) for a, b in matches]
        return mean(a - b for a, b in values) if values and all(None not in v for v in values) else None

    times = [a["turn_ms"] - b["turn_ms"] for a, b in matches]
    return dict(pairs=len(matches), mean_tokens=delta("tokens"), mean_calls=delta("llm_calls"),
                mean_turn_ms=round(mean(times), 2) if times else None, mean_cost=delta("estimated_cost"))


def _quality(matches):
    if not matches:
        return {}
    result = {}
    for dimension in sorted(matches[0][0]["scores"]):
        deltas = []
        for a, b in matches:
            left, right = a["scores"][dimension], b["scores"][dimension]
            if None not in (left, right):
                deltas.append(left - right)
        result[dimension] = dict(pairs=len(deltas), mean_delta=mean(deltas) if deltas else None,
                                 wins=sum(d > 0 for d in deltas), ties=deltas.count(0),
                                 losses=sum(d < 0 for d in deltas))
    return result


def _compare(pairs, candidate, baseline):
    matches = [(p["conditions"][candidate], p["conditions"][baseline]) for p in pairs]
    answered = [(a, b) for a, b in matches if "generation_failed" not in (a["status"], b["status"])]
    graded = [(a, b) for a, b in answered if a["scores"] and b["scores"]]
    single = [(a, b) for a, b in answered if a["usage"]["llm_calls"] == b["usage"]["llm_calls"] == 1]
    complete = [match for match, p in zip(matches, pairs, strict=True) if p["graded"]]
    return dict(pairs=len(matches), answered_pairs=len(answered), graded_pairs=len(graded),
                mixed_format_pairs=sum(a["evidence_format"] != b["evidence_format"] for a, b in graded),
                all_cost_delta=_cost_delta(matches), single_call_cost_delta=_cost_delta(single),
                graded_cost_delta=_cost_delta(graded), dimensions=_quality(graded),
                graded_triplets=len(complete), triplet_cost_delta=_cost_delta(complete),
                triplet_dimensions=_quality(complete))


def _comparisons(pairs):
    if not pairs:
        return {}
    return {f"{a}_vs_{b}": _compare(pairs, a, b)
            for a, b in (("recall", "window"), ("recall", "full"), ("window", "full"))}


def analyze(run, *, judge=None, rates=None, judge_rates=None):
    """Analyze one complete generation run and optionally its blind grading ledger."""
    validate_rates(rates)
    validate_rates(judge_rates)
    if judge_rates is not None and judge is None:
        raise ValueError("Judge rates require --judge")
    data, answers = ablation.load_run(run)
    grades, judging = {}, None
    if judge is not None:
        config, grades, attempts = judge_runs.load_grades(judge, data, answers)
        judging = _judging(config, grades, attempts, judge_rates)
    pairs = _pairs(data, answers, grades, rates)
    injected = [p for p in pairs if p["recall_injected"]]
    controls = [p for p in pairs if not p["recall_injected"]]
    trials = [c for p in pairs for c in p["conditions"].values()]
    coverage = dict(questions=len({s["prefix"]["context"]["question"] for s in data["blocks"].values()}),
                    prefixes=len(data["blocks"]), triplets=len(pairs), injected=len(injected),
                    controls=len(controls), answered_triplets=sum(p["answered"] for p in pairs),
                    graded_triplets=sum(p["graded"] for p in pairs),
                    statuses=dict(Counter(t["status"] for t in trials)),
                    missing={t["file"]: t["status"] for t in trials if t["status"] != "graded"})
    groups = {}
    for group in GROUPS:
        rows = [r for r in answers.values() if r["group"] == group]
        graded = sum(p["conditions"][group]["status"] == "graded" for p in pairs)
        groups[group] = dict(graded=graded, **_generation(rows, rates))
    summary = dict(provider=data["provider"], model=data["model"], manifest_sha256=data["sha256"],
                   rates_per_million=rates, judge_rates_per_million=judge_rates, coverage=coverage,
                   generation=_generation(list(answers.values()), rates), groups=groups, judge=judging,
                   comparisons=_comparisons(injected), controls=_comparisons(controls))
    return summary, pairs


def _preview(summary):
    groups = {}
    for name, group in summary["groups"].items():
        groups[name] = {k: group[k] for k in ("answered", "graded", "corrections", "mean_turn_ms",
                                               "tokens_per_completion", "cost_per_completion")}
        groups[name].update(tokens=group["total"]["tokens"], calls=group["total"]["llm_calls"])
    judge = summary["judge"]
    if judge:
        judge = dict(graded=judge["graded"], calls=judge["total"]["llm_calls"], tokens=judge["total"]["tokens"],
                     estimated_cost=judge["total"]["estimated_cost"])
    return dict(coverage=summary["coverage"], groups=groups, judge=judge,
                graded_pairs={k: v["graded_pairs"] for k, v in summary["comparisons"].items()})


def configure(parser):
    parser.add_argument("--run", type=Path, required=True, help="Completed debate-memory-ablation directory")
    parser.add_argument("--judge", type=Path, help="Matching judge directory, including any inherited attempts")
    parser.add_argument("--rates", nargs=3, type=float, metavar=("HIT", "MISS", "OUTPUT"),
                        help="Answer model rates per million tokens")
    parser.add_argument("--judge-rates", nargs=3, type=float, metavar=("HIT", "MISS", "OUTPUT"),
                        help="Judge model rates per million tokens")
    parser.add_argument("--output", type=Path, help="New directory for summary.json and pairs.jsonl")
    parser.set_defaults(handler=main, parser=parser)


def main(args):
    try:
        summary, pairs = analyze(args.run, judge=args.judge, rates=args.rates, judge_rates=args.judge_rates)
        if args.output:
            args.output.mkdir(parents=True, exist_ok=False)
            write_json(args.output / "summary.json", summary)
            with (args.output / "pairs.jsonl").open("w", encoding="utf-8") as f:
                for pair in pairs:
                    print(json.dumps(pair), file=f)
        print(json.dumps(_preview(summary) if args.output else summary, indent=2))
    except (AttributeError, LookupError, OSError, TypeError, ValueError) as exc:
        args.parser.error(str(exc))
