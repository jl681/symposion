"""Evaluate earlier peer readings independently of any later decision or answer."""

from collections import Counter

from ..shared.digest import json_digest
from ..shared.reports import usage
from . import semantic, traces
from .reading_controls import controls
from .reading_rubric import ANCHORS, VIEW, build_job, from_trace


def schedule(directory):
    """Keep the control key, reading omissions and subsequent outcomes off the wire."""
    manifest, rows, _, _ = traces.load_dataset(directory)
    jobs, index = {}, {}
    for name, question, peer, reading, expected in controls():
        sid = json_digest([VIEW, name])[:24]
        jobs[VIEW, sid] = build_job(sid, question, peer.argument, peer.act, reading)
        index[name] = dict(sample_id=sid, expected=expected)
    for row in rows:
        name = row["id"]
        available = row["reading"] is not None
        if (name in index or row["stages"].get(VIEW, {}).get("valid", False) is not available
                or available != (row["focus"] is not None)):
            raise ValueError("Inconsistent reading trace")
        link = index[name] = dict(sample_id=None, status=row["status"], failure_stage=row["failure_stage"])
        if available:
            sid = json_digest([VIEW, name])[:24]
            kind, job = from_trace(sid, row)
            jobs[VIEW, sid] = job
            link.update(sample_id=sid, focus_kind=kind)
    if len(jobs) != sum(link["sample_id"] is not None for link in index.values()):
        raise ValueError("Duplicate reading sample ID")
    return manifest["dataset_digest"], jobs, index


def _coverage(records):
    counts = Counter(semantic.status(r) for r in records)
    # N/A has no references. An evidenced unknown prevents a full-mark reading.
    counts["full_marks"] = sum(
        1 for r in records if r and "grades" in r
        and all(g["score"] == 2 for g in r["grades"].values() if g["evidence_refs"]))
    return counts


def summary(jobs, index, rows):
    latest = semantic.attempts(jobs, rows)
    historical, checks, missing = [], {}, Counter()
    for name, link in index.items():
        if link["sample_id"] is None:
            missing[link["failure_stage"] or "unavailable"] += 1
            continue
        row = latest.get((VIEW, link["sample_id"]))
        if "expected" not in link:
            historical.append((link, row))
            continue
        checks[name] = semantic.check_control(link, row)
    records = [r for _, r in historical]
    outcomes = _coverage(records)
    return dict(opportunities=len(index) - len(checks), unavailable=dict(missing), eligible=len(records),
                graded=outcomes["graded"], full_marks=outcomes["full_marks"],
                judge_failed=outcomes["judge_failed"], pending=outcomes["pending"],
                dimensions=semantic.scores(records, ANCHORS),
                by_focus={kind: semantic.scores([r for link, r in historical if link["focus_kind"] == kind], ANCHORS)
                          for kind in sorted({link["focus_kind"] for link, _ in historical})},
                by_outcome={status: dict(_coverage([r for link, r in historical if link["status"] == status]))
                            for status in sorted({link["status"] for link, _ in historical})},
                calibration=semantic.calibration(checks),
                validation_errors=sum(r.get("error_type") == "validation" for r in rows),
                repairs=sum("repair" in r for r in rows), judge_usage=usage([r["metrics"] for r in rows]))


def run(directory, client, output=None, *, live=False, resume=False, limit=None, workers=1):
    return semantic.run(directory, client, output, schedule=schedule, summary=summary, policy="peer_reading_v1",
                        live=live, resume=resume, limit=limit, workers=workers)


def configure(parser):
    semantic.configure(parser, live_help="Send selected public arguments and private readings",
                       limit_help="Maximum pending samples, starting with six calibration cases")


def main(args):
    semantic.main(args, run, omit=("by_focus",))
