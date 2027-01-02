"""Compare proposed revisions, original answers and committed belief snapshots."""

from collections import Counter

from ..shared.digest import json_digest
from ..shared.reports import usage
from . import semantic, traces
from .belief_audit import replay
from .belief_controls import controls
from .belief_rubric import ANCHORS, ANSWER, DECISION, answer_job, decision_job


def schedule(directory):
    """Schedule each original proposal once, independently of any later fixed replies."""
    manifest, rows, _, _ = traces.load_dataset(directory)
    jobs, answers, checks, links = {}, {}, {}, {}
    for name, question, revision, peer, answer, expected in controls():
        view = ANSWER if answer else DECISION
        sid = json_digest([view, name])[:24]
        jobs[view, sid] = (answer_job(sid, question, revision, answer) if answer
                           else decision_job(sid, question, revision, peer.argument))
        checks[name] = dict(view=view, sample_id=sid, expected=expected)
    for row, proposal, graph, answer in replay(rows):
        name = row["id"]
        link = links[name] = dict(status=row["status"], failure_stage=row["failure_stage"],
                                 operation=None, decision_id=None, answer_id=None)
        if not proposal or proposal.operation is None:
            continue
        sid = json_digest([DECISION, name])[:24]
        link.update(operation=proposal.operation.value, decision_id=sid)
        jobs[DECISION, sid] = decision_job(sid, row["question"], proposal, graph)
        if answer:
            aid = json_digest([ANSWER, name])[:24]
            link["answer_id"] = aid
            answers[ANSWER, aid] = answer_job(aid, row["question"], proposal, answer)
    jobs.update(answers)
    expected_jobs = len(checks) + sum(bool(link[k]) for link in links.values() for k in ("decision_id", "answer_id"))
    if len(jobs) != expected_jobs:
        raise ValueError("Duplicate belief evaluation sample")
    return manifest["dataset_digest"], jobs, dict(controls=checks, traces=links)


def _operations(pairs):
    classified = Counter()
    unknown = 0
    for link, row in pairs:
        if semantic.status(row) == "graded":
            actual = row["grades"]["operation"]["score"]
            if actual is None:
                unknown += 1
            else:
                classified[link["operation"], actual] += 1
    return dict(classified=sum(classified.values()), unknown=unknown,
                matched=sum(n for (op, effect), n in classified.items() if op == effect),
                by_declared={op: {effect: n for (key, effect), n in classified.items() if key == op}
                             for op in sorted({link["operation"] for link, _ in pairs})})


def _decisions(pairs):
    return dict(semantic.grade_summary([row for _, row in pairs], ANCHORS), operations=_operations(pairs))


def summary(jobs, index, rows):
    latest = semantic.attempts(jobs, rows)
    controls = {name: semantic.check_control(link, latest.get((link["view"], link["sample_id"])))
                for name, link in index["controls"].items()}
    links = list(index["traces"].values())
    missing = Counter(link["failure_stage"] or "no_active_claims" for link in links if not link["decision_id"])
    proposals = [(link, latest.get((DECISION, link["decision_id"]))) for link in links if link["decision_id"]]
    replies = [(link, latest.get((ANSWER, link["answer_id"]))) for link in links if link["answer_id"]]
    decisions = _decisions(proposals)
    answers = semantic.grade_summary([row for _, row in replies], ("alignment",))
    by_operation = {}
    for op in sorted({link["operation"] for link, _ in proposals}):
        subset = [(link, row) for link, row in proposals if link["operation"] == op]
        matching = [r for link, r in replies if link["operation"] == op]
        by_operation[op] = dict(outcomes=dict(Counter(link["status"] for link, _ in subset)),
                                decisions=semantic.grade_summary([r for _, r in subset], ANCHORS),
                                answers=semantic.grade_summary(matching, ("alignment",)))
    outcomes = Counter(link["status"] for link in links)
    changes = Counter(link["status"] for link, _ in proposals if link["operation"] != "retain")
    return dict(opportunities=len(links), unavailable=dict(missing),
                outcomes=dict(outcomes), proposed_changes_by_outcome=dict(changes),
                committed=dict(snapshots=outcomes["committed"], changes=changes["committed"]),
                decisions=decisions, answers=answers, by_operation=by_operation,
                decisions_by_outcome={s: _decisions([(link, r) for link, r in proposals if link["status"] == s])
                                      for s in ("committed", "withheld", "failed")},
                alignment_by_outcome={
                    s: semantic.grade_summary([r for link, r in replies if link["status"] == s], ("alignment",))
                    for s in ("committed", "withheld")},
                calibration=semantic.calibration(controls),
                judge_failed=decisions["judge_failed"] + answers["judge_failed"],
                validation_errors=sum(r.get("error_type") == "validation" for r in rows),
                repairs=sum("repair" in r for r in rows), judge_usage=usage([r["metrics"] for r in rows]))


def run(directory, client, output=None, *, live=False, resume=False, limit=None, workers=1):
    return semantic.run(directory, client, output, schedule=schedule, summary=summary, policy="belief_evaluation_v1",
                        live=live, resume=resume, limit=limit, workers=workers)


def configure(parser):
    semantic.configure(parser, live_help="Send private proposals and independently check available answers",
                       limit_help="Maximum pending samples in order of controls, decisions and answers")


def main(args):
    semantic.main(args, run, omit=("by_operation", "decisions_by_outcome"))
