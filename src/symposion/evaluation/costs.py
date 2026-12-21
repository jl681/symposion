"""Analyze saved answer runs offline, including failed agent turns."""

import json
from math import isfinite
from pathlib import Path
from statistics import mean, median

from symposion.instrumentation import usage_totals
from .memory_answers import GROUPS, summarize


def estimate(totals, rates):
    """Rates per million cache-hit input, cache-miss input and output tokens."""
    if rates is None:
        return None
    counts = [totals[k] for k in ("cache_hits", "cache_misses", "output_tokens")]
    if None in counts or sum(counts[:2]) != totals["input_tokens"]:
        return None
    return sum(n * rate for n, rate in zip(counts, rates, strict=True)) / 1_000_000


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
        if args.rates and not all(isfinite(v) and v >= 0 for v in args.rates):
            raise ValueError("Use finite nonnegative rates")
        print(json.dumps(analyze(args.directory, args.rates), indent=2))
    except (KeyError, OSError, ValueError, TypeError) as exc:
        args.parser.error(str(exc))
