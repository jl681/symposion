"""Analyze saved answer runs offline, including failed agent turns."""

import json
from math import isfinite
from pathlib import Path
from statistics import mean, median

from symposion.instrumentation import usage_totals
from .reports import GROUPS, summarize, usage


def estimate(totals, rates):
    """Rates per million cache-hit input, cache-miss input and output tokens."""
    if rates is None:
        return None
    counts = [totals[k] for k in ("cache_hits", "cache_misses", "output_tokens")]
    if None in counts or sum(counts[:2]) != totals["input_tokens"]:
        return None
    return sum(n * rate for n, rate in zip(counts, rates, strict=True)) / 1_000_000


def ratio(numerator, denominator):
    return numerator / denominator if denominator and numerator is not None else None


def _total(records, key):
    values = [m.get(key) for m in records]
    return None if None in values else sum(values)


def totals(records, rates=None):
    """Preserve unknown counts, including when aggregating whole trials."""
    result = usage(records)
    result["cache_hits"] = _total(records, "cache_hits")
    result["cache_misses"] = _total(records, "cache_misses")
    inputs, outputs = result["input_tokens"], result["output_tokens"]
    result["tokens"] = inputs + outputs if None not in (inputs, outputs) else None
    result["cache_hit_rate"] = ratio(result["cache_hits"], inputs)
    result["input_per_call"] = ratio(inputs, result["llm_calls"])
    result["estimated_cost"] = estimate(result, rates)
    return result


def check_metrics(metrics):
    for key in ("llm_calls", "request_errors", "input_tokens", "output_tokens", "cache_hits", "cache_misses"):
        value = metrics.get(key)
        if value is None and key not in ("llm_calls", "request_errors"):
            continue
        if type(value) is not int or value < 0:
            raise ValueError(f"Invalid usage measurement: {key}")
    elapsed = metrics["llm_ms"]
    if (type(elapsed) not in (float, int) or not isfinite(elapsed) or elapsed < 0
            or metrics["request_errors"] > metrics["llm_calls"]):
        raise ValueError("Invalid elapsed time or request error count")
    hits, misses, inputs = (metrics.get(k) for k in ("cache_hits", "cache_misses", "input_tokens"))
    if None not in (hits, misses, inputs) and hits + misses != inputs:
        raise ValueError("Cache split does not match input tokens")


def validate_rates(rates):
    if rates is not None and (len(rates) != 3 or not all(isfinite(v) and v >= 0 for v in rates)):
        raise ValueError("Expected three finite nonnegative rates per million tokens")


def analyze(directory, rates=None):
    config = json.loads((directory / "config.json").read_text(encoding="utf-8"))
    groups = {}
    for group in GROUPS:
        rows = []
        for probe in config["probes"]:
            path = directory / f"{probe}-{group}.json"
            row = json.loads(path.read_text(encoding="utf-8"))
            if (row["probe"], row["group"]) != (probe, group):
                raise ValueError(f"Inconsistent case: {path.name}")
            rows.append(row)
        totals = usage_totals([u for row in rows for u in row["usage"]])
        failures = usage_totals([u for row in rows if "agent_error" in row for u in row["usage"]])
        times = [row["seconds"] * 1000 for row in rows]
        judged = [r for r in rows if "grade" in r or "judge_error" in r]
        judges = [m for r in judged for m in r.get("judge_metrics", [])]
        judge_totals = None
        if judged and all(r.get("judge_metrics") for r in judged):
            judge_totals = {}
            for key in ("llm_calls", "input_tokens", "output_tokens", "llm_ms"):
                values = [m[key] for m in judges]
                judge_totals[key] = sum(values) if None not in values else None
        groups[group] = dict(**summarize(rows)[group], **totals,
                             mean_turn_ms=round(mean(times), 2), median_turn_ms=round(median(times), 2),
                             estimated_answer_cost=estimate(totals, rates),
                             failed_turn_usage=failures, judge_usage=judge_totals)
    return dict(mode=config.get("mode", "dialogue"), model=config["model"],
                rates_per_million=rates, groups=groups)


def configure(parser):
    parser.add_argument("directory", type=Path)
    parser.add_argument("--rates", nargs=3, type=float, metavar=("HIT", "MISS", "OUTPUT"),
                        help="Answer model prices per million tokens in the same currency")
    parser.set_defaults(handler=main, parser=parser)


def main(args):
    try:
        validate_rates(args.rates)
        print(json.dumps(analyze(args.directory, args.rates), indent=2))
    except (KeyError, OSError, ValueError, TypeError) as exc:
        args.parser.error(str(exc))
