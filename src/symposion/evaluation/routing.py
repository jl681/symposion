"""Evaluate tool selection and recall intent against fixed dialogue history."""

import json
from collections import Counter
from dataclasses import asdict
from pathlib import Path
from statistics import mean
from time import monotonic

from symposion.agent.actions import ActionBatch, RecallMemory
from symposion.agent.tool_registry import DEFAULT_TOOLS
from symposion.agent.dialogue import execute_turn
from symposion.agent.semantic_retrieval import retrieve_memories
from symposion.instrumentation import Meter
from symposion.knowledge.corpus import Corpus
from symposion.models.client import ModelClient, add_model_options
from symposion.models.embeddings import MultilingualE5
from symposion.paths import PACKAGE, ROOT
from .memory_answers import write_json
from .memory_dataset import load_pilot

DATA = PACKAGE / "data/routing_pilot.json"
ROUTES = {
    "direct": {"answer_from_memory"},
    "memory": {"recall_memory", "answer_from_memory"},
    "corpus": {"search", "read", "answer"},
    "hybrid": {"recall_memory", "search", "read", "answer"},
}


def score(case, actions, intent, hits, *, action_path=None):
    # Runtime enforces order for reads/citations. Either source may come first.
    required = ROUTES[case["route"]]
    forbidden = [a for a in actions if a not in required]
    path = actions if action_path is None else action_path
    result = dict(route_ok=set(path) == required, forbidden=forbidden)
    if "intent" in case:
        result["intent_ok"] = all(intent.get(k) == v for k, v in case["intent"].items())
        turns = [m.turn_id for m in hits] if hits is not None else None
        expected = case["turns"]
        if not expected:
            result["evidence_ok"] = turns == []
        elif case["intent"]["temporal_intent"] in ("earliest", "latest"):
            result["evidence_ok"] = bool(turns) and turns[0] == expected[0]
        else:
            result["evidence_ok"] = turns is not None and set(expected) <= set(turns)
    return result


def evaluate_case(case, pilot, client, corpus, encoder):
    meter = Meter(client, agent_id="mill", stage="answer")
    cutoff = len(pilot.turns) - pilot.window_size
    candidates = [m for m in pilot.memories if m.turn_id <= cutoff]
    actions, intent, batches = [], {}, []
    hits = None
    recalling = False

    rejected = []
    action_path = []

    def reject(event):
        start = event["step"] - 1
        rejected.append(dict(event, actions=action_path[start:]))
        del action_path[start:]

    def observe(action):
        members = action.actions if isinstance(action, ActionBatch) else (action,)

        if isinstance(action, ActionBatch):
            specs = [DEFAULT_TOOLS.for_action(a) for a in action.actions]
            if any(s.corpus_tool for s in specs) and any(isinstance(a, RecallMemory) for a in action.actions):
                step = len(action_path) + 1
                batches.append(dict(step=step, effective_scope="hybrid"))
        for member in members:
            name = DEFAULT_TOOLS.for_action(member).name
            actions.append(name)
            action_path.append(name)
            if isinstance(member, RecallMemory):
                intent.update(asdict(member))

    def recall(request):
        nonlocal hits, recalling
        recalling = True
        ranked = retrieve_memories(case["question"], candidates, encoder,
                                   top_k=pilot.top_k, intent=request)
        hits = tuple(h.memory for h in ranked)
        recalling = False
        return hits

    start = monotonic()
    row = dict(id=case["id"], question=case["question"], actions=actions, intent=intent,
               hybrid_batches=batches, corrections=[], rejections=rejected, action_path=action_path)
    try:
        turn = execute_turn(case["question"], corpus, meter, pilot.turns[cutoff:],
                            agentic=True, recall=recall, on_decision=observe, on_rejection=reject,
                            on_correction=row["corrections"].append)
        row["answer"] = asdict(turn.answer)
    except (ValueError, RuntimeError) as exc:
        if meter.errors or recalling:
            raise  # Stop on infrastructure failures, not policy mistakes.
        row["error"] = str(exc)
    row.update(turn_ms=round((monotonic() - start) * 1000, 2), metrics=meter.report(),
               completed="answer" in row, hits=None if hits is None else [m.turn_id for m in hits],
               **score(case, actions, intent, hits, action_path=action_path))
    return row


def summarize(rows):
    def average(key):
        values = [r[key] for r in rows if key in r]
        return mean(values) if values else None

    def total(key):
        values = [r["metrics"][key] for r in rows]
        return None if None in values else sum(values)

    decisions = sum(len(r["actions"]) for r in rows)
    forbidden = sum(len(r["forbidden"]) for r in rows)
    corrected = [r for r in rows if r["corrections"]]
    replanned = [r for r in rows if any(e["retry"] for e in r.get("rejections", []))]
    reasons = Counter(e["code"] for r in rows for e in r.get("rejections", []))
    return dict(trials=len(rows), rejection_counts=dict(reasons), replan_trials=len(replanned),
                completed_after_replan=sum(r["completed"] for r in replanned),
                correction_trials=len(corrected),
                corrected_answers=sum(r["completed"] for r in corrected),
                recall_trials=sum("intent_ok" in r for r in rows),
                routing_accuracy=average("route_ok"), intent_accuracy=average("intent_ok"),
                evidence_accuracy=average("evidence_ok"), completion_rate=average("completed"),
                forbidden_action_rate=forbidden / decisions if decisions else None,
                mean_turn_ms=average("turn_ms"), llm_calls=total("llm_calls"),
                input_tokens=total("input_tokens"), output_tokens=total("output_tokens"))


def configure(parser):
    add_model_options(parser)
    parser.add_argument("--live", action="store_true", help="Run model calls instead of previewing cases")
    parser.add_argument("--probes", nargs="+")
    parser.add_argument("--repeat", type=int, default=1)
    parser.add_argument("--directory", type=Path, default=ROOT / "data/processed/mill")
    parser.add_argument("--output", type=Path, default=ROOT / "runs/routing-pilot")
    parser.set_defaults(handler=main, parser=parser)


def main(args):
    cases = json.loads(DATA.read_text(encoding="utf-8"))
    if args.probes:
        cases = [c for c in cases if c["id"] in args.probes]
        if len(cases) != len(args.probes):
            args.parser.error("Unknown or duplicate probe ID")
    if args.repeat < 1:
        args.parser.error("Expected a positive repeat count")
    if not args.live:
        print(json.dumps(dict(cases=cases, trials=len(cases) * args.repeat), ensure_ascii=False, indent=2))
        return
    try:
        pilot = load_pilot()
        corpus = Corpus(args.directory)
        client = ModelClient.configure(args.provider, args.model, live=True)
        encoder = MultilingualE5()
        out = args.output
        out.mkdir(parents=True, exist_ok=True)
        if any(out.iterdir()):
            raise ValueError("Choose an empty output directory to preserve previous results")
        write_json(out / "config.json", dict(provider=args.provider, model=client.model,
                   encoder=encoder.cache_key, corpus=str(args.directory.resolve()), cases=cases,
                   repeat=args.repeat, window_size=pilot.window_size, top_k=pilot.top_k))
        rows = []
        with (out / "per_trial.jsonl").open("x", encoding="utf-8") as log:
            for iteration in range(1, args.repeat + 1):
                for case in cases:
                    print(case["id"], iteration, flush=True)
                    row = evaluate_case(case, pilot, client, corpus, encoder)
                    row["iteration"] = iteration
                    print(json.dumps(row, ensure_ascii=False), file=log, flush=True)
                    rows.append(row)
        summary = summarize(rows)
        summary["by_probe"] = {
            case["id"]: summarize([row for row in rows if row["id"] == case["id"]])
            for case in cases
        }
        write_json(out / "summary.json", summary)
        print(json.dumps(summary, indent=2))
    except (OSError, ValueError, RuntimeError) as exc:
        args.parser.error(str(exc))
