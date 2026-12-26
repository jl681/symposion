"""Run philosophical debates on a common question."""

import json
import sqlite3
import sys
from dataclasses import asdict
from pathlib import Path

from symposion.agent.display import display
from symposion.agent.philosopher import validate_corpus
from symposion.knowledge.corpus import Corpus
from symposion.mas.checkpoint import RoundCheckpoint
from symposion.mas.context_budget import budget_from_config, memory_options
from symposion.mas.debate_sessions import (
    OPTIONS, configure_sessions, create_checkpoint, open_sessions, restore_options,
)
from symposion.mas.termination import TerminationPolicy
from symposion.mas.messages import CHALLENGES
from symposion.mas.runner import (
    PROFILES, QUESTION, corpus_path, demo, exchange_demo, structured_exchange_demo, execute_debate,
)
from symposion.mas.runtime import Participant
from symposion.mas.transcript import exchange_row, two_round_rows
from symposion.models.client import ModelClient, add_model_options


def display_two_rounds(args, checkpoint, openings, plan, replies):
    for round_id, results in enumerate((openings, replies), 1):
        if round_id == 2 and plan:
            print("Chair |", plan.error or plan.reason)
            for task in plan.assignments:
                print(f"{task.recipient} ← {task.source_message}/{task.source_node} | "
                      f"{CHALLENGES[task.challenge]} {task.excerpt}")
            if args.metrics:
                print(json.dumps(plan.metrics), file=sys.stderr)
        for result in results:
            stage = result.metrics["stage"]
            print(f"Round {round_id} | {stage} | {result.agent_id}")
            if args.metrics:
                print(json.dumps(result.metrics), file=sys.stderr)
            if result.error:
                print(result.error, file=sys.stderr)
            else:
                display(result.answer, PROFILES[result.agent_id])
    if args.transcript:
        args.transcript.parent.mkdir(parents=True, exist_ok=True)
        with args.transcript.open("x", encoding="utf-8") as stream:
            for row in two_round_rows(openings, plan, replies, question=args.question,
                                      topology=args.topology, provider=args.provider,
                                      live=args.live, matched_rounds=args.matched_rounds):
                print(json.dumps(row, ensure_ascii=False, sort_keys=checkpoint is not None), file=stream)
    if not replies or (plan and plan.error) or any(r.error for r in replies):
        raise SystemExit(1)


def configure(parser):
    add_model_options(parser)
    parser.add_argument("question", nargs="?")
    parser.add_argument("--agents", nargs="+", choices=PROFILES)
    parser.add_argument("--topology", choices=["independent", "decentralized", "centralized", "hybrid"])
    parser.add_argument("--memory", choices=("full", "window", "recall"),
                        help="Speaker answer context: full history (default), recent rounds, or recent rounds with recall")
    parser.add_argument("--window-size", type=int, metavar="N",
                        help="Recent rounds to keep for window and recall (default 1)")
    parser.add_argument("--max-memory-chars", type=int, metavar="N",
                        help="Character limit for the recalled JSON array in recall mode (default 2048)")
    parser.add_argument("--memory-top-k", type=int, metavar="K",
                        help="Maximum older records in recall mode, excluding active beliefs (default 3)")
    parser.add_argument("--matched-rounds", action="store_true",
                        help="Use two structured turns per speaker, with private self-critique for independent")
    parser.add_argument("--dynamic-termination", action="store_true",
                        help="Assess progress after completed dialogue rounds")
    parser.add_argument("--min-rounds", type=int, help="First eligible round including opening (default 2)")
    parser.add_argument("--max-rounds", type=int, help="Hard limit including opening (default 5)")
    parser.add_argument("--belief-revision", action="store_true",
                        help="Track private debate commitments before selecting dialogue acts")
    parser.add_argument("--dialogue-acts", action="store_true",
                        help="Select a dialogue act after each private peer reading")
    parser.add_argument("--peer-understanding", action="store_true",
                        help="Read one peer argument privately before each structured response")
    parser.add_argument("--structured-arguments", action="store_true",
                        help="Use typed argument graphs instead of flat message text in decentralized exchange")
    parser.add_argument("--transcript", type=Path, help="Save a new debate JSONL transcript")
    parser.add_argument("--directory", type=Path, help="Corpus root with one directory per agent ID")
    parser.add_argument("--metrics", action="store_true", help="Write per-agent metrics to stderr")
    parser.add_argument("--trace", action="store_true", help="Show model requests and tool schemas")
    parser.add_argument("--live", action="store_true", help="Generate debate turns using the model API")
    configure_sessions(parser)


def main(args):
    try:
        store = open_sessions(args)
        if args.list_sessions:
            return
        checkpoint = None
        if args.resume is not None:
            checkpoint = RoundCheckpoint(store, args.resume)
            restore_options(args, checkpoint, PROFILES)
        else:
            args.provider = args.provider or "deepseek"
            args.memory = args.memory or "full"
            vars(args).update(memory_options(budget_from_config(vars(args))))
            args.agents = args.agents or ["epictetus", "epicurus"]
            args.topology = args.topology or "independent"
            if args.question is None:
                args.question = QUESTION
        _run(args, store, checkpoint)
    except (ValueError, OSError, sqlite3.Error, RuntimeError, LookupError) as exc:
        args.parser.error(str(exc))


def _run(args, store, checkpoint):
    if args.matched_rounds:
        if len(args.agents) != 2 or args.peer_understanding or args.dynamic_termination:
            args.parser.error("--matched-rounds requires two speakers and fixed stages without peer reading")
        args.structured_arguments = True
    termination = None
    if args.dynamic_termination:
        if not args.dialogue_acts:
            args.parser.error("--dynamic-termination requires --dialogue-acts")
        limits = {k: getattr(args, k) for k in ("min_rounds", "max_rounds") if getattr(args, k) is not None}
        try:
            termination = TerminationPolicy(**limits)
        except ValueError as exc:
            args.parser.error(str(exc))
    elif args.min_rounds is not None or args.max_rounds is not None:
        args.parser.error("Round limits require --dynamic-termination")
    if args.belief_revision and not args.dialogue_acts:
        args.parser.error("--belief-revision requires --dialogue-acts")
    if args.dialogue_acts and not args.peer_understanding:
        args.parser.error("--dialogue-acts requires --peer-understanding")
    if args.peer_understanding and not args.structured_arguments:
        args.parser.error("--peer-understanding requires --structured-arguments")
    if args.topology in ("centralized", "hybrid") and args.peer_understanding:
        args.parser.error("Peer reading and dialogue acts require decentralized exchange")
    if args.transcript and args.topology == "independent" and not args.matched_rounds:
        args.parser.error("--transcript requires exchange or --matched-rounds")
    if args.structured_arguments and args.topology == "independent" and not args.matched_rounds:
        args.parser.error("--structured-arguments requires exchange or --matched-rounds")
    if args.transcript and args.transcript.exists():
        args.parser.error("Transcript already exists. Choose a new path.")
    if not args.live and args.question != QUESTION:
        args.parser.error("Custom questions require --live. The offline preview searches for 'pain'.")
    if not args.live and "mill" in args.agents:
        args.parser.error("The offline preview supports Epictetus and Epicurus only.")
    replay = checkpoint is not None and checkpoint.debate.status == "completed"
    mode = "Live" if args.live else "Scripted retrieval preview (no model calls)"
    if replay:
        mode = "Saved debate replay (no model calls)"
    print(f"{mode} | {args.topology} | {args.question}")
    participants = []
    for index, key in enumerate(args.agents):
        path = args.directory / key if args.directory else corpus_path(key, args.live)
        if checkpoint is not None and args.directory is None:
            path = Path(checkpoint.debate.participants[index].corpus_id)
        print(f"{key} | {path}")
        if not path.is_dir():
            command = "ingest" if key == "mill" else "import-classics"
            raise ValueError(f"Missing corpus: {path}. Run symposion {command} --download "
                             "or specify --directory.")
        participants.append(Participant(PROFILES[key], Corpus(path)))
    client = (ModelClient(args.provider, args.model, "") if replay else
              ModelClient.configure(args.provider, args.model, live=args.live))
    if args.session is not None:
        for p in participants:
            validate_corpus(p.profile, p.corpus)
        checkpoint = create_checkpoint(args, store, participants, client)
    config = {key: getattr(args, key) for key in OPTIONS}
    output = execute_debate(args.question, participants, client, args.topology, config,
                            trace=args.trace, checkpoint=checkpoint, resume=args.resume is not None)
    if args.topology in ("centralized", "hybrid") or (args.matched_rounds and args.topology == "independent"):
        display_two_rounds(args, checkpoint, *output)
        return
    if args.topology == "decentralized":
        events = output
        results = [event.result for event in events]
        if args.transcript:
            args.transcript.parent.mkdir(parents=True, exist_ok=True)
            with args.transcript.open("x", encoding="utf-8") as stream:
                for event in events:
                    row = exchange_row(
                        event, question=args.question, provider=args.provider, live=args.live,
                        structured=args.structured_arguments, matched_rounds=args.matched_rounds,
                        termination=termination, belief_revision=args.belief_revision,
                        dialogue_acts=args.dialogue_acts, peer_understanding=args.peer_understanding)
                    print(json.dumps(row, ensure_ascii=False, sort_keys=checkpoint is not None), file=stream)
    else:
        results = output

    for index, result in enumerate(results):
        if args.topology == "decentralized":
            event = events[index]
            print(f"Round {event.round_id} | {result.metrics['stage']} | {result.agent_id}")
            if result.reading:
                print("Private reading |", json.dumps(asdict(result.reading), ensure_ascii=False))
            if result.revision:
                revision = result.revision
                status = "committed" if event.beliefs_after is not None else "uncommitted"
                op = revision.operation.value if revision.operation else "skip"
                print(f"Private revision | {status} | {revision.belief_id} {op} | {revision.reason}")
            if result.decision:
                print("Dialogue act |", json.dumps(asdict(result.decision), ensure_ascii=False))
            if event.message:
                target = event.message.target_message_id or "-"
                if event.message.target_refs:
                    target += f" refs={','.join(event.message.target_refs)}"
                print(f"Message {event.message.id} | target {target}")
        if args.metrics:
            print(json.dumps(result.metrics), file=sys.stderr)
        if result.error:
            print(f"{result.agent_id} failed: {result.error}", file=sys.stderr)
        else:
            display(result.answer, PROFILES[result.agent_id])
        if termination and event.termination:
            check = event.termination
            if args.metrics and check.metrics:
                print(json.dumps(check.metrics), file=sys.stderr)
            if check.error:
                print(f"Progress check failed, continuing: {check.error}", file=sys.stderr)
            if check.assessment:
                print(f"Progress | {check.assessment.status} | {check.assessment.reason}")
                for change in check.assessment.changes:
                    print(f"Change | {change.ref} | {change.kind} | {change.summary}")
            if check.policy_reason:
                print("Continuing |", check.policy_reason)
            if check.stop_reason:
                print(f"Debate stopped | {check.stop_reason} | Round {event.round_id}")
                if check.question_for_user:
                    print("Question for user |", check.question_for_user)
    if any(r.error for r in results):
        raise SystemExit(1)
