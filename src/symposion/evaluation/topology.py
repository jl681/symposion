"""Compare four debate topologies at two structured turns per speaker."""

import hashlib
import json
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from dataclasses import asdict
from pathlib import Path

from symposion.agent.dialogue import STEPS
from symposion.domain.profile import EPICTETUS_PROFILE, EPICURUS_PROFILE
from symposion.evaluation import topology_ablation, topology_fixed
from symposion.evaluation.reports import write_json
from symposion.instrumentation import BudgetedClient
from symposion.knowledge.corpus import Corpus
from symposion.domain.argument import ARGUMENT_SCHEMA_VERSION
from symposion.mas.centralized import run_chaired
from symposion.mas.decentralized import run_decentralized
from symposion.mas.independent import run_self_critique
from symposion.mas.runtime import Participant
from symposion.mas.transcript import exchange_row, two_round_rows
from symposion.models.client import ModelClient, add_model_options
from symposion.paths import PACKAGE, ROOT

PROFILES = (EPICTETUS_PROFILE, EPICURUS_PROFILE)
TOPOLOGIES = ("independent", "decentralized", "centralized", "hybrid")
DATA = PACKAGE / "data/topology_pilot.json"


def corpus_hashes(directory):
    return {file.name: hashlib.sha256(file.read_bytes()).hexdigest()
            for file in sorted(directory.glob("*.jsonl"))}


def schedule(cases, repeat):
    """Rotate the starting topology across question/repetition blocks."""
    offset = 0
    for iteration in range(1, repeat + 1):
        for case in cases:
            for topology in TOPOLOGIES[offset:] + TOPOLOGIES[:offset]:
                yield dict(probe=case["id"], iteration=iteration, topology=topology,
                           transcript=f'{case["id"]}-{iteration}-{topology}.jsonl')
            offset = (offset + 1) % len(TOPOLOGIES)


def run_trial(question, topology, participants, client, *, controlled=False, shared_plan=None):
    # Each runner creates fresh agents and sessions. Only profiles and corpora are shared.
    metadata = dict(question=question, provider=client.provider, live=True, matched_rounds=True)
    if topology == "decentralized":
        events = run_decentralized(question, participants, client, structured=True, matched_rounds=True,
                                   controlled=controlled)
        return [exchange_row(event, structured=True, **metadata) for event in events]
    if topology == "independent":
        openings, replies = run_self_critique(question, participants, client, controlled=controlled)
        plan = None
    else:
        openings, plan, replies = run_chaired(question, participants, client, topology=topology,
                                             shared_plan=shared_plan)
    return two_round_rows(openings, plan, replies, topology=topology, **metadata)


def usage(metrics):
    def total(key):
        values = [m[key] for m in metrics]
        return None if None in values else sum(values)

    return dict(llm_calls=total("llm_calls"), request_errors=total("request_errors"),
                input_tokens=total("input_tokens"), output_tokens=total("output_tokens"),
                llm_ms=round(total("llm_ms"), 2))


def measure(rows):
    speakers = [r["result"] for r in rows if "result" in r]
    chairs = [r["chair"] for r in rows if "chair" in r]
    metrics = [s["metrics"] for s in speakers]
    chair_metrics = [c["metrics"] for c in chairs]
    errors = [s["error"] for s in speakers + chairs if s["error"]]
    answered = sum(s["answer"] is not None for s in speakers)
    failed = next((r for r in rows if (r.get("result") or r["chair"])["error"]), None)
    budget = {}
    if "token_budget" in rows[0]:
        stops = [m.get("budget_stop") for m in chair_metrics + metrics]
        budget["budget_stop"] = next(filter(None, stops), None)
    return dict(**budget, completed=answered == 4 and not errors, errors=errors,
                failure_stage=failed["stage"] if failed else None,
                turns=len(speakers), answered=answered,
                first_pass_attempts=sum(m["first_pass_valid"] is not None for m in metrics),
                first_pass_valid=sum(m["first_pass_valid"] is True for m in metrics),
                corrections=sum(m["correction_count"] for m in metrics),
                recovered=sum(m["recovered"] is True for m in metrics),
                chair=usage(chair_metrics), **usage(metrics + chair_metrics))


def summarize(trials):
    def group(rows):
        completed = sum(r["completed"] for r in rows)
        failures = Counter(r["failure_stage"] for r in rows if r["failure_stage"])
        openings_complete = len(rows) - failures["opening"]
        attempts = sum(r["first_pass_attempts"] for r in rows)
        valid = sum(r["first_pass_valid"] for r in rows)
        return dict(trials=len(rows), completed=completed, completion_rate=completed / len(rows),
                    failure_stages=dict(failures), openings_complete=openings_complete,
                    completion_after_openings=completed / openings_complete if openings_complete else None,
                    planned_turns=4 * len(rows), attempted_turns=sum(r["turns"] for r in rows),
                    answered=sum(r["answered"] for r in rows), first_pass_attempts=attempts,
                    first_pass_valid=valid, first_pass_rate=valid / attempts if attempts else None,
                    corrections=sum(r["corrections"] for r in rows),
                    recovered=sum(r["recovered"] for r in rows),
                    chair=usage([r["chair"] for r in rows]), **usage(rows))

    return {name: group([r for r in trials if r["topology"] == name])
            for name in dict.fromkeys(r["topology"] for r in trials)}


def report(config, trials):
    blocks = []
    for case in config["cases"]:
        for iteration in range(1, config["repeat"] + 1):
            group = [r for r in trials if r["probe"] == case["id"] and r["iteration"] == iteration]
            if len(group) == len(TOPOLOGIES):
                blocks.append(dict(probe=case["id"], iteration=iteration,
                                   all_opened=all(r["failure_stage"] != "opening" for r in group),
                                   all_completed=all(r["completed"] for r in group)))
    summary = dict(planned=len(config["schedule"]), recorded=len(trials),
                   by_topology=summarize(trials), blocks=blocks, trials=trials)
    if "token_budget" in config:
        summary["token_budget"] = config["token_budget"]
        for name, group in summary["by_topology"].items():
            group["budget_stops"] = dict(Counter(t["budget_stop"] for t in trials
                                                 if t["topology"] == name and t["budget_stop"]))
    if "communication_ablation" in config:
        summary["communication_ablation"] = config["communication_ablation"]
    if "fixed_inputs" in config:
        fixed = config["fixed_inputs"]
        summary["fixed_inputs"] = dict(sha256=fixed["sha256"], policy=fixed["policy"],
                                       source_opening_failures=fixed["opening_failures"])
        for group in summary["by_topology"].values():
            group["replayed_turns"] = 2 * group["trials"]
            group["attempted_turns"] -= group["replayed_turns"]
            group["answered"] -= group["replayed_turns"]
    return summary


def run(config, participants, client, out, *, resume, workers=1):
    fixed = topology_fixed.prepare(config, {p.profile.agent_id: p.corpus for p in participants})
    topology_ablation.prepare(config, fixed)
    controlled = "communication_ablation" in config
    config_path = out / "config.json"
    if resume:
        if json.loads(config_path.read_text(encoding="utf-8")) != config:
            raise ValueError("Run configuration changed. Choose a new output directory.")
    else:
        out.mkdir(parents=True, exist_ok=True)
        if any(out.iterdir()):
            raise ValueError("Choose an empty output directory or use --resume")
        write_json(config_path, config)

    questions = {c["id"]: c["question"] for c in config["cases"]}

    def execute(trial):
        path = out / trial["transcript"]
        question = questions[trial["probe"]]
        block = fixed.get(topology_fixed.key(trial))
        print(trial["probe"], trial["iteration"], trial["topology"], flush=True)
        cached = resume and path.exists()
        if cached:
            rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
            if not rows or any(r["question"] != question or r["topology"] != trial["topology"]
                               or not r.get("matched_rounds") or not r["live"]
                               or r["provider"] != config["provider"]
                               or (r.get("result") or r["chair"])["metrics"]["model"] != client.model
                               for r in rows):
                raise ValueError(f"Incompatible transcript: {path}")
        else:
            roster = topology_fixed.bind(participants, question, block) if block else participants
            active = client
            if "token_budget" in config:
                active = BudgetedClient(client, config["token_budget"], block["opening_tokens"])
            shared = None
            if controlled and trial["topology"] in topology_ablation.CHAIRED:
                shared = topology_ablation.shared_plan(out, trial, block, question, active)
            rows = run_trial(question, trial["topology"], roster, active,
                             controlled=controlled, shared_plan=shared)
            if block:
                for row in rows:
                    row["fixed_opening_sha256"] = block["opening_sha256"]
                    if "token_budget" in config:
                        row["token_budget"] = config["token_budget"]
                    if controlled:
                        row["communication_ablation"] = config["communication_ablation"]
        topology_fixed.check_rows(rows, block, config["agents"])
        topology_ablation.check(out, config, trial, block, rows)
        if not cached:
            temp = path.with_suffix(".tmp")
            with temp.open("w", encoding="utf-8") as stream:
                for row in rows:
                    print(json.dumps(row, ensure_ascii=False), file=stream)
            temp.replace(path)
        result = dict(trial, **measure(rows))
        return result, cached

    # Run different blocks concurrently. The four arms of one block must share
    # one durable chair decision and keep their original order.
    trials = []
    schedule = config["schedule"]
    order = {t["transcript"]: i for i, t in enumerate(schedule)}
    width = len(TOPOLOGIES)
    with (ThreadPoolExecutor(max_workers=workers) if workers > 1 else nullcontext()) as pool:
        dispatch = pool.map if pool else map
        for start in range(0, len(schedule), workers * width):
            batch = schedule[start:start + workers * width]
            for pos in range(width):
                failed = changed = False
                for result, cached in dispatch(execute, batch[pos::width]):
                    trials.append(result)
                    changed |= not cached
                    if result["errors"]:
                        print("Failed:", *result["errors"], flush=True)
                    failed |= not cached and bool(result["request_errors"])
                if changed or len(trials) == len(schedule):
                    trials.sort(key=lambda t: order[t["transcript"]])
                    summary = report(config, trials)
                    write_json(out / "summary.json", summary)
                if failed:
                    raise ValueError("Model request failed. Recorded the trial. Use --resume for remaining trials.")
    print(json.dumps(summary["by_topology"], indent=2))


def configure(parser):
    add_model_options(parser)
    parser.add_argument("--probes", nargs="+", help="Select pilot IDs, e.g. T01 T03")
    parser.add_argument("--repeat", type=int, help="Repetitions per question (default 1 or all fixed pairs)")
    parser.add_argument("--fixed-inputs", type=Path, help="Replay a topology-freeze directory without retrieval")
    parser.add_argument("--communication-ablation", action="store_true",
                        help="Share one chair assignment per fixed pair and align response tasks")
    parser.add_argument("--token-budget", type=int,
                        help="Acceptance limit including openings and chair, checked after each request")
    parser.add_argument("--workers", type=int, default=1, help="Concurrent fixed-input blocks")
    parser.add_argument("--directory", type=Path, default=ROOT / "data/processed/classics")
    parser.add_argument("--output", type=Path, default=ROOT / "runs/topology-pilot")
    parser.add_argument("--live", action="store_true", help="Run the scheduled debates using the model API")
    parser.add_argument("--resume", action="store_true", help="Keep all recorded trials, including failures")
    parser.set_defaults(handler=main, parser=parser)


def main(args):
    if args.communication_ablation and not args.fixed_inputs:
        args.parser.error("--communication-ablation requires --fixed-inputs")
    if args.token_budget is not None and (args.token_budget < 1 or not args.communication_ablation):
        args.parser.error("--token-budget requires a positive limit and --communication-ablation")
    if args.workers < 1 or (args.workers > 1 and not args.fixed_inputs):
        args.parser.error("Use positive workers and fixed inputs for concurrent runs")
    cases = json.loads(DATA.read_text(encoding="utf-8"))
    try:
        fixed = topology_fixed.read_manifest(args.fixed_inputs) if args.fixed_inputs else None
    except (OSError, ValueError, KeyError, TypeError) as exc:
        args.parser.error(str(exc))
    if fixed:
        cases = [case for case in cases if case in fixed["cases"]]
        if not cases or (not args.probes and cases != fixed["cases"]):
            args.parser.error("Fixed cases differ from the pilot questions")
    if args.repeat is None:
        args.repeat = fixed["repeat"] if fixed else 1
    if args.probes:
        cases = [c for c in cases if c["id"] in args.probes]
        if len(cases) != len(args.probes):
            args.parser.error("Unknown or duplicate probe ID")
    if args.repeat < 1:
        args.parser.error("Expected a positive repeat count")
    if args.resume and not args.live:
        args.parser.error("--resume requires --live")
    try:
        client = ModelClient.configure(args.provider, args.model, live=args.live)
        trials = list(schedule(cases, args.repeat))
        config = dict(dataset="topology_pilot", cases=cases, repeat=args.repeat,
                      provider=client.provider, model=client.model, matched_rounds=True,
                      argument_schema_version=ARGUMENT_SCHEMA_VERSION, steps_per_turn=STEPS,
                      agents=[p.agent_id for p in PROFILES], trials=len(trials), schedule=trials)
        if not args.live and not fixed:
            print(json.dumps(config, ensure_ascii=False, indent=2))
            return
        participants = []
        config["profiles"] = [asdict(p) for p in PROFILES]
        config["corpora"] = {}
        for profile in PROFILES:
            path = args.directory / profile.agent_id
            participants.append(Participant(profile, Corpus(path)))
            config["corpora"][profile.agent_id] = corpus_hashes(path)
        if fixed:
            config.update(fixed_inputs=fixed, steps_per_turn=1)
            if args.communication_ablation:
                config["communication_ablation"] = topology_ablation.POLICY
            if args.token_budget is not None:
                config["token_budget"] = args.token_budget
            if not args.live:
                selected = topology_fixed.prepare(config, {p.profile.agent_id: p.corpus for p in participants})
                topology_ablation.prepare(config, selected)
                preview = topology_fixed.describe(fixed)
                if args.token_budget is not None:
                    for item in preview["blocks"]:
                        block = selected.get(topology_fixed.key(item))
                        if block:
                            item["opening_tokens"] = block["opening_tokens"]
                            item["remaining"] = max(0, args.token_budget - block["opening_tokens"])
                preview["blocks"] = [b for b in preview["blocks"] if topology_fixed.key(b) in selected]
                print(json.dumps(dict(config, fixed_inputs=preview), ensure_ascii=False, indent=2))
                return
        run(config, participants, client, args.output, resume=args.resume, workers=args.workers)
    except (OSError, ValueError, KeyError, RuntimeError, TypeError) as exc:
        args.parser.error(str(exc))
