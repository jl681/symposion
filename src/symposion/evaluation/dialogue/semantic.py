"""Bounded, resumable judging for private dialogue decisions."""

import json
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from statistics import mean

from symposion.models.client import ENDPOINTS, ModelClient

from ..shared import judge
from ..shared.costs import check_metrics
from ..shared.digest import json_digest
from ..shared.reports import write_json


def attempts(jobs, rows):
    """Only a malformed initial grade permits one repair. A transport failure ends that job."""
    judge.completed_keys(jobs, rows)
    latest = {}
    for row in rows:
        key = row["view"], row["sample_id"]
        metrics = row["metrics"]
        check_metrics(metrics)
        prior = latest.get(key)
        request_error = row.get("error_type") == "request"
        if (metrics["llm_calls"] != 1 or metrics["request_errors"] != int(request_error)
                or row.get("repair") != ("reference_groups_v1" if prior else None)
                or prior and (prior.get("error_type") != "validation" or "repair" in prior)):
            raise ValueError("Invalid dialogue judge attempt history")
        latest[key] = row
    return latest


def status(row):
    if row is None or (row.get("error_type") == "validation" and "repair" not in row):
        return "pending"
    return "graded" if "grades" in row else "judge_failed"


def scores(records, dimensions_to_check):
    graded = [r["grades"] for r in records if r and "grades" in r]
    dimensions = {}
    for name in dimensions_to_check:
        entries = [g[name] for g in graded if g[name]["evidence_refs"]]
        values = [entry["score"] for entry in entries if entry["score"] is not None]
        dimensions[name] = dict(scored=len(values), na=len(graded) - len(entries),
                                unknown=len(entries) - len(values), mean=mean(values) if values else None,
                                counts={str(n): values.count(n) for n in range(3)})
    return dimensions


def grade_summary(records, dimensions):
    """Count available decisions independently of applicable and determinate scores."""
    counts = Counter(status(row) for row in records)
    return dict(eligible=len(records), graded=counts["graded"], pending=counts["pending"],
                judge_failed=counts["judge_failed"], dimensions=scores(records, dimensions))


def calibration(checks):
    return dict(total=len(checks), graded=sum("matched" in c for c in checks.values()),
                matched=sum(c.get("matched", False) for c in checks.values()), cases=checks)


def check_control(link, row):
    check = dict(status=status(row), expected=link["expected"])
    if row and "grades" in row:
        actual = {k: row["grades"][k]["score"] for k in link["expected"]}
        check.update(actual=actual, matched=actual == link["expected"])
    return check


def _load(output, config, index):
    rows = judge.load_attempts(output, config)
    if json.loads((output / "index.json").read_text(encoding="utf-8")) != index:
        raise ValueError("Changed evaluation index")
    return rows


def _execute(client, jobs, index, rows, keys, output, workers, summary):
    # Checkpoint every attempt on the main thread before scheduling any correction.
    latest = attempts(jobs, rows)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        while keys:
            batch = keys[:workers]
            futures = {pool.submit(judge.grade, client, *jobs[key], repair=key in latest): key for key in batch}
            for future in as_completed(futures):
                key = futures[future]
                row = future.result()
                if row.get("error_type") == "request":
                    row["error"] = "Judge request failed"
                latest[key] = row
                rows.append(row)
                write_json(output / "results.json", rows)
                print(key[1], row.get("error", "graded"), file=sys.stderr, flush=True)
            write_json(output / "summary.json", summary(jobs, index, rows))
            if any(latest[k].get("error_type") == "request" for k in batch):
                raise ValueError("Judge request failed. Resume to continue the remaining samples.")
            keys = [key for key in keys if status(latest.get(key)) == "pending"]


def run(directory, client, output, *, schedule, summary, policy, live, resume, limit, workers):
    if ((live or resume) and output is None or not 1 <= workers <= 8
            or limit is not None and limit < 1):
        raise ValueError("Supply --output for live or resume, 1–8 workers and a positive sample limit")
    digest, jobs, index = schedule(directory)
    config = dict(judge.configuration(client, jobs), policy=policy,
                  dataset_digest=digest, index_digest=json_digest(index))
    rows = _load(output, config, index) if resume else []
    latest = attempts(jobs, rows)
    keys = [k for k in jobs if status(latest.get(k)) == "pending"][:limit]
    report = summary(jobs, index, rows)
    if output and not resume:
        output.mkdir(mode=0o700, parents=True, exist_ok=False)
        for name, data in (("config", config), ("index", index), ("results", rows), ("summary", report)):
            write_json(output / f"{name}.json", data)
    if not live:
        return dict(report, planned_samples=len(keys), max_new_calls=sum(1 if k in latest else 2 for k in keys))
    _execute(client, jobs, index, rows, keys, output, workers, summary)
    return summary(jobs, index, rows)


def configure(parser, *, live_help, limit_help):
    parser.add_argument("--traces", type=Path, required=True, help="Verified dialogue-traces directory")
    parser.add_argument("--provider", choices=ENDPOINTS, default="deepseek")
    parser.add_argument("--judge-model", help="Defaults to deepseek-v4-pro for DeepSeek")
    parser.add_argument("--output", type=Path, help="Private evaluation directory")
    parser.add_argument("--limit", type=int, help=limit_help)
    parser.add_argument("--workers", type=int, default=1, help="Concurrent isolated grades (1–8)")
    parser.add_argument("--live", action="store_true", help=live_help)
    parser.add_argument("--resume", action="store_true", help="Verify a saved run or complete it with --live")


def main(args, run, *, omit=()):
    try:
        model = args.judge_model or ("deepseek-v4-pro" if args.provider == "deepseek" else None)
        client = ModelClient.configure(args.provider, model, live=args.live)
        report = run(args.traces, client, args.output, live=args.live, resume=args.resume,
                     limit=args.limit, workers=args.workers)
        print(json.dumps({k: v for k, v in report.items() if k not in omit}, indent=2, ensure_ascii=False))
        if args.live and (report["judge_failed"] or any(c["status"] == "judge_failed"
                                                       for c in report["calibration"]["cases"].values())):
            raise SystemExit(1)
    except (LookupError, OSError, TypeError, ValueError) as exc:
        args.parser.error(str(exc))
