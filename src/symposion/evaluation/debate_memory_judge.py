"""Blindly score valid fixed-prefix debate answers against authorized history."""

import json
import sys
from collections import Counter
from pathlib import Path
from statistics import mean

from symposion.models.client import ENDPOINTS, ModelClient

from . import topology_judge as judge
from .debate_memory_ablation import load_run
from .debate_memory_rubric import build_job
from .reports import usage, write_json
from .topology_fixed import _digest


def schedule(directory, *, legacy=False):
    """Validate every trial first. Keep the answer-to-condition mapping local."""
    data, rows = load_run(directory)
    return _jobs(data, rows, legacy)


def _jobs(data, rows, legacy):
    jobs, index = {}, {}
    for name, row in rows.items():
        signature = _digest(row)
        sample_id = signature[:24] if row["answer"] is not None else None
        index[name] = dict(sha256=signature, sample_id=sample_id)
        if sample_id is None:
            continue
        prefix = data["blocks"][row["block"]]["prefix"]
        rubric, request = build_job(prefix, row["answer"], sample_id, legacy=legacy)
        key = rubric.view, sample_id
        if key in jobs:
            raise ValueError("Duplicate blind sample")
        jobs[key] = rubric, request
    return dict(sorted(jobs.items())), index


def _attempts(jobs, rows, recovery=False):
    done = judge.completed_keys(jobs, rows)
    rejected = Counter()
    expected = (None, "reference_groups_v1")
    if recovery:
        expected += ("paired_references_v2",)
    for row in rows:
        key = row["view"], row["sample_id"]
        if rejected[key] >= len(expected) or row.get("repair") != expected[rejected[key]]:
            raise ValueError("Unexpected judge repair history")
        if row.get("error_type") == "validation":
            rejected[key] += 1
    return done, rejected


def summary(jobs, index, rows, recovery=False):
    done, rejected = _attempts(jobs, rows, recovery)
    graded = [r["grades"] for r in rows if "grades" in r]
    dimensions = {}
    for name in sorted({k for g in graded for k in g}):
        values = [g[name]["score"] for g in graded if g[name]["score"] is not None]
        dimensions[name] = dict(scored=len(values), na=len(graded) - len(values),
                                mean=mean(values) if values else None)
    failed = sum(n == (3 if recovery else 2) for n in rejected.values())
    return dict(trials=len(index), generation_failures=len(index) - len(jobs), eligible=len(jobs),
                graded=len(done), failed=failed, pending=len(jobs) - len(done) - failed,
                validation_errors=sum(rejected.values()), repairs=sum("repair" in r for r in rows),
                paired_retries=sum(r.get("repair") == "paired_references_v2" for r in rows),
                dimensions=dimensions, judge_usage=usage([r["metrics"] for r in rows]))


def _config(client, jobs, index, legacy):
    return dict(judge.configuration(client, jobs), index_sha256=_digest(index),
                policy="debate-memory-v1" if legacy else "debate-memory-v2")


def _load(output, config, index):
    rows = judge.load_attempts(output, config)
    if json.loads((output / "index.json").read_text(encoding="utf-8")) != index:
        raise ValueError("Saved sample mapping changed")
    return rows


def load_grades(directory, data, answers):
    """Verify saved judgments against the exact frozen inputs without calling a provider."""
    saved = json.loads((directory / "config.json").read_text(encoding="utf-8"))
    client = ModelClient(saved["provider"], saved["judge_model"], "")
    legacy = saved["policy"] == "debate-memory-v1"
    jobs, index = _jobs(data, answers, legacy)
    config = _config(client, jobs, index, legacy)
    recovery = "original_attempts_sha256" in saved
    if recovery:
        if legacy:
            raise ValueError("Recovery requires the paired evidence format")
        config["original_attempts_sha256"] = saved["original_attempts_sha256"]
    rows = _load(directory, config, index)
    if recovery:
        # Recovery copies the entire original ledger. No second directory is needed.
        split = next((i for i, r in enumerate(rows) if r.get("repair") == "paired_references_v2"), len(rows))
        original = rows[:split]
        if (_digest(original) != config["original_attempts_sha256"] or summary(jobs, index, original)["pending"]
                or any(r.get("repair") != "paired_references_v2" for r in rows[split:])):
            raise ValueError("Invalid original judge attempts in recovery")
    _, rejected = _attempts(jobs, rows, recovery)
    accepted = {row["sample_id"]: row for row in rows if "grades" in row}
    grades = {}
    for name, link in index.items():
        sid = link["sample_id"]
        if sid is None:
            continue
        row = accepted.get(sid)
        exhausted = rejected["debate_memory", sid] == (3 if recovery else 2)
        status = "graded" if row else "judge_failed" if exhausted else "pending"
        evidence_format = None
        if row:
            inherited = recovery and row.get("repair") != "paired_references_v2"
            evidence_format = "list" if legacy or inherited else "paired"
        grades[name] = dict(status=status, evidence_format=evidence_format,
                            scores={k: v["score"] for k, v in row["grades"].items()} if row else None)
    return config, grades, rows


def run(directory, client, output=None, *, live=False, resume=False, limit=None, recover_from=None):
    if (live and not output) or (resume and not live) or (limit is not None and limit < 1):
        raise ValueError("Use --output for live runs, --live for resume and a positive sample limit")
    legacy = resume and json.loads((output / "config.json").read_text())["policy"] == "debate-memory-v1"
    jobs, index = schedule(directory, legacy=legacy)
    config = _config(client, jobs, index, legacy)
    rows = []
    recovery = recover_from is not None
    if recovery:
        original, _ = schedule(directory, legacy=True)
        rows = _load(recover_from, _config(client, original, index, True), index)
        if summary(original, index, rows)["pending"]:
            raise ValueError("Expected a completed first-format judge run")
        config["original_attempts_sha256"] = _digest(rows)
    if resume:
        saved = _load(output, config, index)
        if saved[:len(rows)] != rows:
            raise ValueError("Changed original judge attempts")
        rows = saved
    elif output:
        output.mkdir(parents=True, exist_ok=False)
        write_json(output / "config.json", config)
        write_json(output / "index.json", index)
        write_json(output / "results.json", rows)
    done, rejected = _attempts(jobs, rows, recovery)
    attempts = 3 if recovery else 2
    keys = [k for k in jobs if k not in done and rejected[k] < attempts][:limit]
    report = summary(jobs, index, rows, recovery)
    if output:
        write_json(output / "summary.json", report)
    if not live:
        return dict(report, planned_samples=len(keys), requested=sum(len(jobs[k][0].criteria) for k in keys),
                    fixed_na=sum(len(jobs[k][0].fixed_scores) for k in keys))
    for key in keys:
        for attempt in range(rejected[key], attempts):
            row = judge.grade(client, *jobs[key], repair=attempt == 1)
            if attempt == 2:
                row["repair"] = "paired_references_v2"
            rows.append(row)
            write_json(output / "results.json", rows)
            report = summary(jobs, index, rows, recovery)
            write_json(output / "summary.json", report)
            print(key[1], row.get("error", "graded"), file=sys.stderr, flush=True)
            if row.get("error_type") == "request":
                raise ValueError("Judge request failed. Saved progress. Use --resume to retry.")
            if "grades" in row:
                break
    return report


def configure(parser):
    parser.add_argument("--run", type=Path, required=True, help="Finished debate-memory-ablation directory")
    parser.add_argument("--provider", choices=ENDPOINTS, default="deepseek")
    parser.add_argument("--judge-model", help="Defaults to deepseek-v4-pro for DeepSeek")
    parser.add_argument("--output", type=Path, help="New private directory for the index, grades and usage")
    parser.add_argument("--limit", type=int, help="Maximum eligible samples to grade this invocation")
    parser.add_argument("--live", action="store_true", help="Send isolated samples to the judge API")
    parser.add_argument("--resume", action="store_true", help="Continue a matching preview or unfinished run")
    parser.add_argument("--recover-from", type=Path,
                        help="Carry over a finished v1 run and retry only rejected grades once in a new directory")
    parser.set_defaults(handler=main, parser=parser)


def main(args):
    try:
        model = args.judge_model or ("deepseek-v4-pro" if args.provider == "deepseek" else None)
        client = ModelClient.configure(args.provider, model, live=args.live)
        report = run(args.run, client, args.output, live=args.live, resume=args.resume, limit=args.limit,
                     recover_from=args.recover_from)
        print(json.dumps(report, indent=2))
        if args.live and report["failed"]:
            raise SystemExit(1)
    except (AttributeError, LookupError, OSError, TypeError, ValueError) as exc:
        args.parser.error(str(exc))
