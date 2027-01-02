"""Offline audit of structured speaker failures, answer correction and publication."""

import json
from collections import Counter
from pathlib import Path

from ..shared.costs import ratio
from ..shared.reports import write_json
from .archive import audit, load_run
from .dataset import POLICIES
from .diagnostics import rates, summarize
from .regression import compare


def run(*, run_dir=None, transcript=None, output=None, baseline=None):
    if (run_dir is None) == (transcript is None):
        raise ValueError("Choose a matched run or a transcript")
    if baseline is not None and run_dir is None:
        raise ValueError("Comparing a baseline requires --run")
    if run_dir is not None:
        saved = load_run(run_dir, allow_missing=baseline is not None)
        turns = saved.turns
        statuses = Counter(t["status"] for t in saved.trials.values())
    else:
        rows = [json.loads(line) for line in transcript.read_text(encoding="utf-8").splitlines() if line.strip()]
        execution, turns = audit(rows, "transcript")
        statuses = Counter([execution["status"]])

    responses = [t for t in turns if t["stage"] == "response"]
    attempted = sum(statuses.values()) - statuses["blocked_opening"] - statuses["missing"]
    completed = attempted - sum(statuses[k] for k in ("agent_failure", "incomplete_round", "prefix", "continue"))
    report = dict(
        source="ablation" if run_dir is not None else "transcript",
        debates=dict(statuses=dict(statuses), attempted=attempted, completed=completed,
                     completion_rate=ratio(completed, attempted)),
        openings=summarize([t for t in turns if t["stage"] == "opening"]),
        responses=summarize(responses),
        by_revision={key: rates([t for t in responses if t["has_revision_statement"] is present])
                     for key, present in (("with_statement", True), ("without_statement", False),
                                          ("unavailable", None))},
    )
    if run_dir is not None:
        report["by_policy"] = {p: rates([t for t in responses if t["policy"] == p]) for p in POLICIES}
    if baseline is not None:
        report["regression"], pairs = compare(load_run(baseline), saved)
    if output is not None:
        output.mkdir(parents=True, exist_ok=False)
        with (output / "per_attempt.jsonl").open("x", encoding="utf-8") as stream:
            for turn in turns:
                print(json.dumps(turn), file=stream)
        if baseline is not None:
            with (output / "per_trial.jsonl").open("x", encoding="utf-8") as stream:
                for pair in pairs:
                    print(json.dumps(pair), file=stream)
        write_json(output / "summary.json", report)
    return report


def configure(parser):
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--run", dest="run_dir", type=Path, help="Saved dialogue-ablation directory with debates")
    source.add_argument("--transcript", type=Path, help="One structured decentralized debate JSONL")
    parser.add_argument("--baseline", type=Path, help="Compare --run with the original --reuse-openings source")
    parser.add_argument("--output", type=Path, help="New folder for summary.json and per_attempt.jsonl")


def main(args):
    try:
        result = run(run_dir=args.run_dir, transcript=args.transcript, output=args.output, baseline=args.baseline)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError) as exc:
        args.parser.error(f"Cannot audit dialogue reliability: {exc}")
    print(json.dumps(result, indent=2))
