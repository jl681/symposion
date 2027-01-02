"""Check the selected dialogue act independently of any subsequent response."""

from collections import Counter
from dataclasses import asdict
from itertools import groupby

from symposion.mas.deliberation.acts import ActDecision, DialogueAct
from symposion.mas.deliberation.targets import target_candidates
from symposion.mas.memory.records import ArgumentRef

from ..shared.digest import json_digest
from ..shared.reports import usage
from . import semantic, traces
from .act_controls import controls
from .act_rubric import ANCHORS, VIEW, build_job
from .belief_audit import opening_message, replay
from .dataset import access_from_input
from .trace_views import public_history


def _choices(rows):
    """Rebuild each prefix from openings and complete rounds, including on answer failures."""
    def key(item):
        row = item[0]
        return row["trial_id"], row["round_id"]

    prefixes = {}
    for (trial, n), group in groupby(replay(rows), key=key):
        pair = list(group)
        first, second = (item[0] for item in pair)
        if n == 2:
            prefixes[trial] = (first["question"], [opening_message(first, second["speaker"]),
                                                   opening_message(second, first["speaker"])])
        question, messages = prefixes[trial]
        access = access_from_input(dict(id=trial, question=question, reader=first["speaker"], next_round=n,
                                        messages=[asdict(m) for m in messages]))
        for row, proposal, _, _ in pair:
            speaker = row["speaker"]
            if (row["question"] != question or speaker not in access.agents
                    or row["inbox_ids"] != [m.id for m in access.inbox(speaker)]
                    or row["eligible_target_ids"] != [t.message_id for t in target_candidates(access, speaker)]
                    or json_digest(row["history"]) != json_digest(public_history(access, speaker))):
                raise ValueError("Act history differs from the committed prefix")
            choice = row["decision"]
            available = choice is not None
            if (row["stages"].get(VIEW, {}).get("valid", False) is not available
                    or available != (row["failure_stage"] in (None, "answer"))):
                raise ValueError("Act availability differs from decision stages")
            if choice is None:
                yield row, None
                continue
            decision = ActDecision(**dict(choice, act=DialogueAct(choice["act"])))
            yield row, (question, access, speaker, ArgumentRef(**row["focus"]), proposal, decision)
        if first["committed"]:
            messages.extend(answer for _, _, _, answer in pair)


def schedule(directory):
    """Link outcomes locally. One choice per original speaker task, including unpublished turns."""
    manifest, rows, _, _ = traces.load_dataset(directory)
    jobs, index = {}, {}
    for name, args, expected in controls():
        sid = json_digest([VIEW, name])[:24]
        jobs[VIEW, sid] = build_job(sid, *args)
        index[name] = dict(sample_id=sid, expected=expected)
    for row, args in _choices(rows):
        name = row["id"]
        if name in index:
            raise ValueError("Duplicate dialogue act sample")
        link = index[name] = dict(sample_id=None, status=row["status"], failure_stage=row["failure_stage"])
        if args:
            sid = json_digest([VIEW, name])[:24]
            jobs[VIEW, sid] = build_job(sid, *args)
            link.update(sample_id=sid, act=row["decision"]["act"])
    if len(jobs) != sum(link["sample_id"] is not None for link in index.values()):
        raise ValueError("Duplicate dialogue act sample ID")
    return manifest["dataset_digest"], jobs, index


def summary(jobs, index, rows):
    latest = semantic.attempts(jobs, rows)
    checks, historical, missing = {}, [], Counter()
    for name, link in index.items():
        row = latest.get((VIEW, link["sample_id"]))
        if "expected" in link:
            checks[name] = semantic.check_control(link, row)
        elif link["sample_id"] is None:
            missing[link["failure_stage"]] += 1
        else:
            historical.append((link, row))

    def breakdown(key):
        return {value: semantic.grade_summary([r for link, r in historical if link[key] == value], ANCHORS)
                for value in sorted({link[key] for link, _ in historical})}

    return dict(opportunities=len(index) - len(checks), unavailable=dict(missing),
                **semantic.grade_summary([r for _, r in historical], ANCHORS),
                act_counts=dict(Counter(link["act"] for link, _ in historical)),
                by_act=breakdown("act"), by_outcome=breakdown("status"),
                calibration=semantic.calibration(checks),
                validation_errors=sum(r.get("error_type") == "validation" for r in rows),
                repairs=sum("repair" in r for r in rows), judge_usage=usage([r["metrics"] for r in rows]))


def run(directory, client, output=None, *, live=False, resume=False, limit=None, workers=1):
    return semantic.run(directory, client, output, schedule=schedule, summary=summary, policy="dialogue_act_v1",
                        live=live, resume=resume, limit=limit, workers=workers)


def configure(parser):
    semantic.configure(parser, live_help="Send prior publications, selected position and private act decision",
                       limit_help="Maximum pending samples, starting with eight calibration cases")


def main(args):
    semantic.main(args, run, omit=("by_act", "by_outcome"))
