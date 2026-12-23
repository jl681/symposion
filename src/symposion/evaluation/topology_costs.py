"""Audit topology costs offline, separating failures, matched debates and blind grading."""

import json
from collections import Counter, defaultdict
from math import isfinite
from pathlib import Path
from statistics import median

from symposion.mas.transcript import matched_stages

from . import topology, topology_ablation, topology_fixed, topology_quality
from .costs import estimate
from .reports import write_json

STAGES = ("opening", "chair", "second_round")


def _ratio(numerator, denominator):
    return numerator / denominator if denominator and numerator is not None else None


def _total(records, key):
    values = [m.get(key) for m in records]
    return None if None in values else sum(values)


def totals(records, rates=None):
    """Preserve unknown counts, including when aggregating whole trials."""
    result = topology.usage(records)
    result["cache_hits"] = _total(records, "cache_hits")
    result["cache_misses"] = _total(records, "cache_misses")
    inputs, outputs = result["input_tokens"], result["output_tokens"]
    result["tokens"] = inputs + outputs if None not in (inputs, outputs) else None
    result["cache_hit_rate"] = _ratio(result["cache_hits"], inputs)
    result["input_per_call"] = _ratio(inputs, result["llm_calls"])
    result["estimated_cost"] = estimate(result, rates)
    return result


def _check_metrics(metrics):
    for key in ("llm_calls", "request_errors", "input_tokens", "output_tokens", "cache_hits", "cache_misses"):
        value = metrics.get(key)
        if value is None and key not in ("llm_calls", "request_errors"):
            continue
        if type(value) is not int or value < 0:
            raise ValueError(f"Invalid usage measurement: {key}")
    elapsed = metrics["llm_ms"]
    if not isfinite(elapsed) or elapsed < 0 or metrics["request_errors"] > metrics["llm_calls"]:
        raise ValueError("Invalid elapsed time or request error count")
    hits, misses, inputs = (metrics.get(k) for k in ("cache_hits", "cache_misses", "input_tokens"))
    if None not in (hits, misses, inputs) and hits + misses != inputs:
        raise ValueError("Cache split does not match input tokens")


def _stages(rows, trial, config, question, rates):
    name = trial["topology"]
    agents = config["agents"]
    expected = matched_stages(rows, name, agents)
    if len(rows) != len(expected):
        raise ValueError(f"Unexpected stage count in {trial['transcript']}")
    groups = {stage: [] for stage in STAGES}
    for row, (stage, agent) in zip(rows, expected, strict=True):
        result = row["chair" if stage == "assignment" else "result"]
        metrics = result["metrics"]
        if (row["stage"] != stage or metrics["stage"] != stage or metrics["agent_id"] != agent
                or row["topology"] != name or row["question"] != question
                or row["provider"] != config["provider"] or metrics["model"] != config["model"]
                or row["live"] is not True or row["matched_rounds"] is not True):
            raise ValueError(f"Unexpected metadata in {trial['transcript']}")
        if stage != "assignment":
            number = 1 if stage == "opening" else 2
            if (row["round_id"] != number or row["id"] != f"{number}-{agent}" or result["agent_id"] != agent
                    or (result["answer"] is None) == (result["error"] is None)):
                raise ValueError(f"Invalid author turn in {trial['transcript']}")
        _check_metrics(metrics)
        bucket = {"assignment": "chair", "opening": "opening"}.get(stage, "second_round")
        groups[bucket].append(metrics)
    return {stage: totals(metrics, rates) for stage, metrics in groups.items()}


def _read_run(run, rates):
    config = json.loads((run / "config.json").read_text(encoding="utf-8"))
    questions = {case["id"]: case["question"] for case in config["cases"]}
    if (config["dataset"] != "topology_pilot" or config["matched_rounds"] is not True
            or config["agents"] != [p.agent_id for p in topology.PROFILES]
            or not questions or len(questions) != len(config["cases"]) or config["repeat"] < 1
            or config["schedule"] != list(topology.schedule(config["cases"], config["repeat"]))
            or config["trials"] != len(config["schedule"])):
        raise ValueError("Expected a complete matched topology schedule")
    blocks = topology_fixed.prepare(config)
    topology_ablation.prepare(config, blocks)
    measured, trials = [], []
    for trial in config["schedule"]:
        name = trial["transcript"]
        if Path(name).name != name:
            raise ValueError("Expected local transcripts")
        rows = [json.loads(s) for s in (run / name).read_text(encoding="utf-8").splitlines()]
        topology_fixed.check_rows(rows, blocks.get(topology_fixed.key(trial)), config["agents"])
        topology_ablation.check(run, config, trial, blocks.get(topology_fixed.key(trial)), rows)
        stages = _stages(rows, trial, config, questions[trial["probe"]], rates)
        metrics = topology.measure(rows)
        measured.append(dict(trial, **metrics))
        budget = {}
        if "token_budget" in config:
            budget = dict(budget_stop=metrics["budget_stop"], calls=[], blocked_authors=[])
            for row in rows[2:]:
                stage = (row.get("chair") or row["result"])["metrics"]
                if "result" in row and not stage["calls"] and stage["budget_stop"]:
                    budget["blocked_authors"].append(stage["agent_id"])
                for i, call in enumerate(stage["calls"]):
                    kind = "chair" if "chair" in row else ("initial" if i == 0 else "repair")
                    budget["calls"].append(dict(call, agent_id=stage["agent_id"], kind=kind,
                                                stop=stage["budget_stop"] if i + 1 == len(stage["calls"]) else None))
        trials.append(dict(trial, **budget, completed=metrics["completed"], failure_stage=metrics["failure_stage"],
                           corrections=metrics["corrections"], recovered=metrics["recovered"],
                           stages=stages, total=totals(list(stages.values()), rates)))
    original = topology.report(config, measured)
    if original != json.loads((run / "summary.json").read_text(encoding="utf-8")):
        raise ValueError("Transcript measurements differ from the pilot summary")
    matched = {(b["probe"], b["iteration"]) for b in original["blocks"] if b["all_completed"]}
    for trial in trials:
        trial["matched"] = (trial["probe"], trial["iteration"]) in matched
    return config, trials, blocks


def cohort(trials, rates):
    n = len(trials)
    stages = {}
    for name in STAGES:
        stage = totals([t["stages"][name] for t in trials], rates)
        stages[name] = dict(stage, mean_tokens=_ratio(stage["tokens"], n))
    total = totals([t["total"] for t in trials], rates)
    tokens = [t["total"]["tokens"] for t in trials]
    return dict(trials=n, total=total, stages=stages,
                mean_tokens=_ratio(total["tokens"], n),
                median_tokens=median(tokens) if n and None not in tokens else None,
                mean_llm_calls=_ratio(total["llm_calls"], n), mean_llm_ms=_ratio(total["llm_ms"], n),
                mean_cost=_ratio(total["estimated_cost"], n),
                chair_token_share=_ratio(stages["chair"]["tokens"], total["tokens"]),
                corrections=sum(t["corrections"] for t in trials),
                recovered=sum(t["recovered"] for t in trials))


def _group(trials, rates):
    completed = [t for t in trials if t["completed"]]
    overall = cohort(trials, rates)
    return dict(completion_rate=_ratio(len(completed), len(trials)),
                failure_stages=Counter(t["failure_stage"] for t in trials if not t["completed"]),
                tokens_per_completion=_ratio(overall["total"]["tokens"], len(completed)),
                cost_per_completion=_ratio(overall["total"]["estimated_cost"], len(completed)),
                all_attempts=overall, completed=cohort(completed, rates),
                failed=cohort([t for t in trials if not t["completed"]], rates),
                matched=cohort([t for t in trials if t["matched"]], rates))


def analyze(run, *, dataset=None, judge=None, rates=None, judge_rates=None):
    if bool(dataset) != bool(judge) or (judge_rates and not judge):
        raise ValueError("Supply --dataset and --judge together for judge and quality comparisons")
    for prices in (rates, judge_rates):
        if prices is not None and (len(prices) != 3 or not all(isfinite(v) and v >= 0 for v in prices)):
            raise ValueError("Expected three finite nonnegative rates per million tokens")
    config, trials, blocks = _read_run(run, rates)
    groups = {name: _group([t for t in trials if t["topology"] == name], rates)
              for name in topology.TOPOLOGIES}
    report = dict(provider=config["provider"], model=config["model"], rates_per_million=rates,
                  overall=_group(trials, rates), by_topology=groups)
    if "fixed_inputs" in config:
        data = config["fixed_inputs"]
        selected = {topology_fixed.key(t) for t in trials}
        source = [m for b in data["blocks"] if topology_fixed.key(b) in selected
                  for m in b["source_usage"].values()]
        report["fixed_inputs"] = dict(sha256=data["sha256"], replayed_pairs=len(selected),
                                      source_openings_excluded=totals(source, rates))
    if "communication_ablation" in config:
        # The ledger charges the first scheduled consumer. Compare standalone policies
        # with the same chair cost in both arms, without double counting the actual bill.
        chairs = {topology_fixed.key(t): t["stages"]["chair"] for t in trials
                  if t["topology"] == blocks[topology_fixed.key(t)]["chair_owner"]}
        report["shared_chair"] = totals(list(chairs.values()), rates)
        for trial in trials:
            parts = [trial["stages"]["second_round"]]
            if trial["topology"] in topology_ablation.CHAIRED:
                parts.append(chairs[topology_fixed.key(trial)])
            trial["standalone"] = totals(parts, rates)
        for name, group in groups.items():
            arm = [t for t in trials if t["topology"] == name]
            for category, rows in (("all_attempts", arm), ("matched", [t for t in arm if t["matched"]])):
                total = totals([t["standalone"] for t in rows], rates)
                group[category]["standalone_mean_tokens"] = _ratio(total["tokens"], len(rows))
    if judge:
        quality, pairs, attempts = topology_quality.analyze_with_attempts(dataset, judge, run)
        for row in attempts:
            _check_metrics(row["metrics"])
        report["judge"] = dict(provider=quality["judge"]["provider"], model=quality["judge"]["judge_model"],
                               rates_per_million=judge_rates, valid=quality["judge"]["valid"],
                               total=totals([r["metrics"] for r in attempts], judge_rates),
                               rejected=totals([r["metrics"] for r in attempts if "error_type" in r], judge_rates))
        if report["judge"]["total"]["tokens"] is None:
            # A transport failure can leave usage unknown. Keep the measured subtotal separate.
            measured = [r["metrics"] for r in attempts if r["metrics"]["input_tokens"] is not None
                        and r["metrics"]["output_tokens"] is not None]
            report["judge"]["reported_usage"] = totals(measured, judge_rates)
        # Partial judging can leave fewer quality blocks than completed debate blocks.
        blocks = {(b["probe"], b["iteration"]) for b in quality["blocks"] if b["complete"]}
        changes = defaultdict(dict)
        for pair in pairs:
            authors = changes[pair["transcript"]]
            if pair["delta"]:
                authors[pair["agent_id"]] = pair["delta"]
        if set(changes) != {t["transcript"] for t in trials}:
            raise ValueError("Quality dataset and pilot schedules differ")
        for trial in trials:
            trial["quality_matched"] = (trial["probe"], trial["iteration"]) in blocks
            trial["delta_by_author"] = changes[trial["transcript"]]
        for name, group in groups.items():
            subset = [t for t in trials if t["quality_matched"] and t["topology"] == name]
            scores = quality["matched"][name]
            group["quality_comparison"] = dict(trials=len(subset), pairs=scores["paired"],
                                               mean_tokens=cohort(subset, rates)["mean_tokens"],
                                               mean_delta={k: v["delta"] for k, v in scores["changes"].items()})
    return report, trials


def configure(parser):
    parser.add_argument("--run", type=Path, required=True, help="Completed topology pilot")
    parser.add_argument("--dataset", type=Path, help="Matching topology dataset")
    parser.add_argument("--judge", type=Path, help="Matching blind grading run")
    for flag, label in (("--rates", "Debate"), ("--judge-rates", "Judge")):
        parser.add_argument(flag, nargs=3, type=float, metavar=("HIT", "MISS", "OUTPUT"),
                            help=f"{label} prices per million tokens")
    parser.add_argument("--output", type=Path, help="New directory for summary.json and trials.jsonl")
    parser.set_defaults(handler=main, parser=parser)


def main(args):
    try:
        report, trials = analyze(args.run, dataset=args.dataset, judge=args.judge,
                                 rates=args.rates, judge_rates=args.judge_rates)
        if args.output:
            args.output.mkdir(parents=True, exist_ok=False)
            write_json(args.output / "summary.json", report)
            with (args.output / "trials.jsonl").open("w", encoding="utf-8") as stream:
                for trial in trials:
                    print(json.dumps(trial), file=stream)
            for group in [report["overall"], *report["by_topology"].values()]:
                for key in ("all_attempts", "completed", "failed", "matched"):
                    data = group[key]
                    group[key] = dict(trials=data["trials"], mean_tokens=data["mean_tokens"])
                    if "standalone_mean_tokens" in data:
                        group[key]["standalone_mean_tokens"] = data["standalone_mean_tokens"]
                    if key == "matched":
                        group[key]["stage_means"] = {k: v["mean_tokens"] for k, v in data["stages"].items()}
        print(json.dumps(report, indent=2))
    except (OSError, KeyError, TypeError, ValueError) as exc:
        args.parser.error(str(exc))
