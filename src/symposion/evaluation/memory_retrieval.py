"""Compare reference and extracted memories on the dialogue pilot."""

import json
from dataclasses import asdict
from pathlib import Path
from statistics import mean

from symposion.agent.semantic_retrieval import retrieve_memories
from symposion.agent.structured_memory import MemoryCandidate, validate_memory
from symposion.models.embeddings import MultilingualE5
from .memory_dataset import load_pilot
from .metrics import score


def load_extracted(path, pilot):
    refs = {m.turn_id: asdict(m) for m in pilot.memories}
    turns = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        i = row["turn_id"]
        if type(i) is not int or i in turns or not 1 <= i <= len(pilot.turns):
            raise ValueError("Duplicate or invalid extraction turn")
        if row["reference"] != refs.get(i) or not isinstance(row["accepted"], list):
            raise ValueError(f"Incompatible extraction report at turn {i}")
        turns[i] = []
        for item in row["accepted"]:
            if item["turn_id"] != i:
                raise ValueError(f"Wrong memory source at turn {i}")
            candidate = MemoryCandidate(**{k: v for k, v in item.items() if k != "turn_id"})
            turns[i].append(validate_memory(candidate, pilot.turns[i - 1], turn_id=i))
    if len(turns) != len(pilot.turns):
        raise ValueError("Incomplete extraction report")
    return tuple(m for i in sorted(turns) for m in turns[i])


def evidence_key(memory):
    return memory.turn_id, memory.source_field, memory.quote


def evaluate(pilot, groups, encode, k):
    refs = {m.turn_id: evidence_key(m) for m in pilot.memories}
    rows = []
    # Keep the denominator fixed even when extraction missed a target entirely.
    for probe in pilot.probes:
        targets = pilot.retrieval_targets(probe)
        for name, memories in groups.items():
            hits = retrieve_memories(probe.question, memories, encode, top_k=k)
            seen, ranked, details = set(), [], []
            for hit in hits:
                m = hit.memory
                match = (m.turn_id in targets and evidence_key(m) == refs[m.turn_id]
                         and m.turn_id not in seen)
                if match:
                    seen.add(m.turn_id)
                ranked.append(m.turn_id if match else None)
                details.append(dict(memory=asdict(m), similarity=hit.score, credited=match))
            metrics = None
            if targets:
                result = score(ranked, dict.fromkeys(targets, 1), k)
                metrics = {key: result[key] for key in ("precision", "recall", "rr")}
            rows.append(dict(group=name, probe=probe.id, category=probe.category,
                             question=probe.question, targets=targets, hits=details,
                             missed=sorted(set(targets) - seen), metrics=metrics))
    summary = {}
    for name in groups:
        scored = [r for r in rows if r["group"] == name and r["metrics"] is not None]
        summary[name] = dict(
            scored=len(scored), complete=sum(not r["missed"] for r in scored),
            precision=mean(r["metrics"]["precision"] for r in scored),
            recall=mean(r["metrics"]["recall"] for r in scored),
            mrr=mean(r["metrics"]["rr"] for r in scored),
        )
    return summary, rows


def configure(parser):
    parser.add_argument("--extracted", type=Path, help="Optional extraction per_turn.jsonl")
    parser.add_argument("--top-k", type=int, help="Override the pilot cutoff")
    parser.add_argument("--check-only", action="store_true", help="Validate inputs without loading E5")
    parser.add_argument("--output", type=Path, help="New directory for JSON reports")
    parser.set_defaults(handler=main, parser=parser)


def main(args):
    try:
        pilot = load_pilot()
        k = pilot.top_k if args.top_k is None else args.top_k
        if k < 1:
            raise ValueError("Expected positive K")
        groups = {"reference": pilot.memories}
        if args.extracted:
            groups["extracted"] = load_extracted(args.extracted, pilot)
        cutoff = len(pilot.turns) - pilot.window_size
        groups = {name: [m for m in items if m.turn_id <= cutoff]
                  for name, items in groups.items()}
        report = dict(dataset="memory_pilot", window_size=pilot.window_size, k=k,
                      candidates={name: len(items) for name, items in groups.items()},
                      controls=[p.id for p in pilot.probes if not pilot.retrieval_targets(p)])
        if args.extracted:
            report["same_ranker_inputs"] = (
                [m.quote for m in groups["reference"]] == [m.quote for m in groups["extracted"]])
        if args.check_only:
            print(json.dumps(report, indent=2))
            return
        if args.output and args.output.exists():
            raise ValueError("Choose a new output directory")
        encoder = MultilingualE5()
        # Share identical inputs across groups and encode each passage only once.
        passages = {}
        queries = {}

        def encode(question, quotes):
            missing = list(dict.fromkeys(q for q in quotes if q not in passages))
            if question not in queries or missing:
                query, *vectors = encoder(question, missing)
                queries[question] = query
                passages.update(zip(missing, vectors, strict=True))
            return [queries[question], *(passages[q] for q in quotes)]

        scores, rows = evaluate(pilot, groups, encode, k)
        report.update(encoder=encoder.cache_key, scores=scores)
        summary = json.dumps(report, indent=2) + "\n"
        print(summary, end="")
        if args.output:
            args.output.mkdir(parents=True)
            (args.output / "summary.json").write_text(summary, encoding="utf-8")
            (args.output / "per_probe.jsonl").write_text(
                "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows),
                encoding="utf-8")
    except (KeyError, TypeError, OSError, RuntimeError, ValueError) as exc:
        args.parser.error(str(exc))
