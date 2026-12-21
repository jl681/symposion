"""Evaluate structured memory extraction on fixed dialogue turns."""

import json
from dataclasses import asdict
from pathlib import Path

from symposion.agent.memory_extractor import extract_memories
from symposion.agent.structured_memory import validate_memory
from symposion.instrumentation import Meter
from symposion.models.client import ModelClient, add_model_options
from .memory_dataset import load_pilot

LABELS = ("subject", "commitment", "kind")


def score_turn(turn_id, turn, candidates, reference):
    accepted, rejected = [], []
    duplicates = 0
    for candidate in candidates:
        try:
            memory = validate_memory(candidate, turn, turn_id=turn_id)
        except ValueError as exc:
            rejected.append(dict(candidate=asdict(candidate), reason=str(exc)))
            continue
        if memory in accepted:
            duplicates += 1
        else:
            accepted.append(memory)

    # A second label set for the same excerpt must not win by cherry-picking.
    matches = [m for m in accepted if reference and m.source_field == reference.source_field
               and m.quote == reference.quote]
    errors = []
    if reference is None:
        status = "unlabeled"
    elif not matches:
        status = "unmatched" if accepted else "missing"
    elif len(matches) > 1:
        status = "conflict"
    else:
        errors = [key for key in LABELS if getattr(matches[0], key) != getattr(reference, key)]
        status = "mislabeled" if errors else "exact"
    return dict(turn_id=turn_id, status=status, reference=asdict(reference) if reference else None,
                accepted=[asdict(m) for m in accepted], rejected=rejected, duplicates=duplicates,
                label_errors=errors, unmatched_candidates=len(accepted) - len(matches))


def summarize(rows):
    aligned = [r for r in rows if r["status"] in ("exact", "mislabeled")]
    n = sum(r["reference"] is not None for r in rows)
    if not n:
        raise ValueError("No reference memories")
    conflicts = sum(r["status"] == "conflict" for r in rows)
    return dict(
        turns=len(rows), references=n, unique_matches=len(aligned), conflicts=conflicts,
        quote_recall=(len(aligned) + conflicts) / n,
        exact_recall=sum(r["status"] == "exact" for r in rows) / n,
        label_accuracy={
            key: sum(key not in r["label_errors"] for r in aligned) / len(aligned)
            if aligned else None for key in LABELS
        },
        rejected=sum(len(r["rejected"]) for r in rows),
        duplicates=sum(r["duplicates"] for r in rows),
        unmatched_candidates=sum(r["unmatched_candidates"] for r in rows),
    )


def evaluate(pilot, client):
    references = {m.turn_id: m for m in pilot.memories}
    rows = []
    for i, turn in enumerate(pilot.turns, 1):
        try:
            candidates = extract_memories(turn, client)
        except (ValueError, OSError) as exc:
            raise ValueError(f"Extraction failed on turn {i}: {exc}") from exc
        rows.append(score_turn(i, turn, candidates, references.get(i)))
    return rows


def configure(parser):
    add_model_options(parser)
    parser.add_argument("--live", required=True, action="store_true",
                        help="Send one request per pilot turn to the provider")
    parser.add_argument("--output", type=Path, help="New directory for JSON reports")
    parser.set_defaults(handler=main, parser=parser)


def main(args):
    try:
        client = ModelClient.configure(args.provider, args.model)
        if args.output and args.output.exists():
            raise ValueError("Choose a new output directory")
        meter = Meter(client, agent_id="mill", stage="extraction")
        rows = evaluate(load_pilot(), meter)
        report = dict(dataset="memory_pilot", provider=client.provider, model=client.model,
                      metrics=meter.report(), **summarize(rows))
        for row in rows:
            print(f"Turn {row['turn_id']} | {row['status']} | {', '.join(row['label_errors'])}")
        summary = json.dumps(report, indent=2) + "\n"
        print(summary, end="")
        if args.output:
            args.output.mkdir(parents=True)
            (args.output / "summary.json").write_text(summary, encoding="utf-8")
            (args.output / "per_turn.jsonl").write_text(
                "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows),
                encoding="utf-8")
    except (OSError, ValueError) as exc:
        args.parser.error(str(exc))
