"""Measure the message choice before peer reading on paired synthetic histories."""

import json
from contextlib import nullcontext
from dataclasses import replace
from http.client import HTTPException
from pathlib import Path

from symposion.domain.argument import AddressedQuestion, Argument, ArgumentNode, Inference
from symposion.mas.communication.context import AgentContext
from symposion.mas.communication.messages import DebateMessage
from symposion.mas.config import DEFAULT_AGENTS, PROFILES
from symposion.mas.deliberation.targets import select_target, target_candidates
from symposion.mas.memory.ownership import MemoryAccess
from symposion.models.client import ModelClient, add_model_options
from symposion.paths import PACKAGE

from .shared.costs import totals
from .shared.digest import json_digest
from .shared.reports import write_json


PILOT = PACKAGE / "data/target_selection_pilot.json"


def _message(actor, peer, thesis, question, act=None):
    n = 2 if act else 1
    # Only theses, addressed questions and reply metadata reach the selector.
    nodes = [ArgumentNode("t1", "thesis", "interpretation", thesis),
             ArgumentNode("p1", "premise", "interpretation", "Fixture premise.", (f"fixture_{actor}_{n}",))]
    if question:
        nodes.append(AddressedQuestion("q1", "question", "application", question, addressed_to=peer))
    graph = Argument(nodes, [Inference("i1", ("p1",), "t1", "Fixture warrant.")])
    return DebateMessage(f"{n}-{actor}", n, actor, (peer,), "response" if act else "opening",
                         graph.render(), argument=graph, passage_ids=graph.passage_ids, act=act,
                         target_message_id=f"1-{peer}" if act else None, target_refs=("q1",) if act else ())


def schedule(histories):
    """Freeze both orders before making any requests. Labels stay outside MemoryAccess."""
    seen = set()
    for history in histories:
        reader = history["reader"]
        peer, = (actor for actor in DEFAULT_AGENTS if actor != reader)
        messages = (
            _message(reader, peer, history["own_opening"], history["own_question"]),
            _message(peer, reader, history["peer_opening"], history["peer_question"]),
            _message(reader, peer, history["own_reply"], None, history["own_act"]),
            _message(peer, reader, history["peer_reply"], history["peer_follow_up"], "answer_question"),
        )
        access = MemoryAccess("pilot", history["id"], DEFAULT_AGENTS, "decentralized", 3,
                              messages, explicit_targets=True)
        candidates = target_candidates(access, reader)
        shuffled = replace(access, completed=messages[::-1])
        if candidates != target_candidates(shuffled, reader) or [c.round_id for c in candidates] != [1, 2]:
            raise ValueError("Inconsistent target eligibility after delivery reordering")
        if sorted(p["expected_round"] for p in history["probes"]) != [1, 2]:
            raise ValueError("Each history needs one probe per target round")
        for probe in history["probes"]:
            key, question = probe["id"], probe["question"]
            if key in seen:
                raise ValueError("Duplicate target probe")
            seen.add(key)
            context = AgentContext(question, reader, 3, "response", access.inbox(reader))
            expected = candidates[probe["expected_round"] - 1].message_id
            for reverse in ((False, True) if len(seen) % 2 else (True, False)):
                yield access, dict(probe=key, history=history["id"], reader=reader, question=question,
                                   order="reversed" if reverse else "chronological",
                                   expected=expected, previous=context.target.id)


def _trial(client, access, row):
    metrics = {}
    selected = failure = None
    try:
        choice = select_target(client, PROFILES[row["reader"]], row["question"], access,
                               metrics=metrics, reverse_candidates=row["order"] == "reversed")
        selected = choice.target_message_id
    except (ValueError, OSError, HTTPException) as exc:
        failure = type(exc).__name__
    return dict(row, selected=selected, correct=selected == row["expected"],
                failure=failure, metrics=metrics["target_selection"])


def _scores(rows):
    return dict(trials=len(rows), correct=sum(r["correct"] for r in rows),
                gained=sum(r["correct"] and r["previous"] != r["expected"] for r in rows),
                lost=sum(not r["correct"] and r["previous"] == r["expected"] for r in rows),
                failures=sum(r["failure"] is not None for r in rows),
                corrections=sum(r["metrics"]["llm_calls"] - 1 for r in rows),
                usage=totals([r["metrics"] for r in rows]))


def _comparison(rows):
    by_order = {order: {r["probe"]: r for r in rows if r["order"] == order}
                for order in ("chronological", "reversed")}
    normal, reverse = by_order.values()
    valid = [key for key in normal if normal[key]["selected"] and reverse[key]["selected"]]
    same = [key for key in valid if normal[key]["selected"] == reverse[key]["selected"]]
    by_target = {}
    for name, previous in (("earlier", False), ("previous", True)):
        group = [r for r in rows if (r["expected"] == r["previous"]) == previous]
        by_target[name] = dict(trials=len(group), correct=sum(r["correct"] for r in group))
    return dict(**_scores(rows),
                by_order={k: dict(**_scores(list(v.values())), missed=[p for p, r in v.items() if not r["correct"]])
                          for k, v in by_order.items()},
                by_target=by_target,
                complete_pairs=len(valid), same_choice=len(same),
                both_correct=sum(normal[key]["correct"] for key in same),
                order_disagreements=[key for key in valid if key not in same])


def run(client, output=None, *, live=False):
    histories = json.loads(PILOT.read_text(encoding="utf-8"))
    trials = list(schedule(histories))
    baseline = [row for _, row in trials if row["order"] == "chronological"]
    report = dict(dataset=PILOT.stem, dataset_sha256=json_digest(histories),
                  provider=client.provider, model=client.model, live=live,
                  histories=len(histories), probes=len(baseline), planned_trials=len(trials),
                  max_calls=2 * len(trials),
                  previous_round=dict(trials=len(baseline), selection_calls=0,
                                      correct=sum(r["previous"] == r["expected"] for r in baseline)))
    if output:
        output.mkdir(parents=True, exist_ok=False)
    rows = []
    with ((output / "per_trial.jsonl").open("x", encoding="utf-8") if output else nullcontext()) as log:
        for access, row in trials:
            trial = _trial(client, access, row) if live else row
            rows.append(trial)
            if log:
                print(json.dumps(trial, ensure_ascii=False), file=log, flush=True)
    if live:
        report["selection"] = _comparison(rows)
    if output:
        write_json(output / "summary.json", report)
    return report


def configure(parser):
    add_model_options(parser)
    parser.add_argument("--live", action="store_true", help="Call the selector in both candidate orders")
    parser.add_argument("--output", type=Path, help="New folder for the summary and per-trial results")


def main(args):
    try:
        client = ModelClient.configure(args.provider, args.model, live=args.live)
        report = run(client, args.output, live=args.live)
    except (OSError, ValueError) as exc:
        args.parser.error(str(exc))
    print(json.dumps(report, indent=2))
    if report.get("selection", {}).get("failures"):
        raise SystemExit(1)
