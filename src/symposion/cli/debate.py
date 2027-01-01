"""Run philosophical debates on a common question."""

import argparse
import json
import sqlite3
import sys
from dataclasses import asdict
from pathlib import Path

from symposion.cli.display import display
from symposion.agent.philosopher import validate_corpus
from symposion.knowledge.corpus import Corpus
from symposion.mas.communication.messages import CHALLENGES
from symposion.mas.config import (
    DEFAULT_AGENTS, OPTIONS, PRIMARY_TOPOLOGY, PROFILES, QUESTION, DebateConfig,
)
from symposion.cli.debate_sessions import (
    configure_sessions, create_checkpoint, open_sessions, restore_options,
)
from symposion.mas.persistence.checkpoint import RoundCheckpoint
from symposion.mas.persistence.transcript import exchange_row, two_round_rows
from symposion.mas.runner import corpus_path, run_configured
from symposion.mas.runtime import Participant
from symposion.models.client import ModelClient, add_model_options


def configure(parser):
    parser.usage = ("%(prog)s --live [options] [question]\n"
                    "       %(prog)s --resume NAME [--live] [options]\n"
                    "       %(prog)s --list-sessions [--session-db PATH]")
    parser.description = ("Run a Decentralized debate. By default each speaker gives an opening "
                          "argument and responds twice to the other speaker.")
    parser.add_argument("question", nargs="?", help="Debate question (default: virtue and lifelong suffering)")
    parser.add_argument("--live", action="store_true", default=None,
                        help="Allow model API requests for a new or unfinished debate")
    parser.add_argument("--agents", nargs=2, choices=PROFILES, metavar=("FIRST", "SECOND"),
                        help=f"Two distinct speakers from {', '.join(PROFILES)} (default: {' '.join(DEFAULT_AGENTS)})")
    add_model_options(parser)
    configure_sessions(parser)

    memory = parser.add_argument_group("Memory")
    memory.add_argument("--memory", choices=("full", "window", "recall"),
                        help="Use full history (default), recent rounds, or recent rounds with recall")
    memory.add_argument("--window-size", type=int, metavar="N",
                        help="Recent rounds to keep for window and recall (default 1)")
    memory.add_argument("--max-memory-chars", type=int, metavar="N",
                        help="Character limit for the recalled JSON array in recall mode (default 2048)")
    memory.add_argument("--memory-top-k", type=int, metavar="K",
                        help="Maximum older records in recall mode, excluding active beliefs (default 3)")

    rounds = parser.add_argument_group("Rounds")
    rounds.add_argument("--dynamic-termination", action="store_true", default=None,
                        help="Assess progress after completed dialogue rounds")
    rounds.add_argument("--min-rounds", type=int, help="First progress check with dynamic termination (default 2)")
    rounds.add_argument("--max-rounds", type=int, help="Round limit with dynamic termination (default 5)")

    output = parser.add_argument_group("Output")
    output.add_argument("--transcript", type=Path, help="Save a new debate JSONL transcript")
    output.add_argument("--metrics", action="store_true", help="Write per-agent metrics to stderr")
    output.add_argument("--trace", action="store_true", help="Show model requests, including private context")

    advanced = parser.add_argument_group(
        "Advanced", "The four speaker features are on by default. Disabling a step also disables its dependents.")
    advanced.add_argument("--structured-arguments", action=argparse.BooleanOptionalAction,
                          help="Use typed argument graphs")
    advanced.add_argument("--peer-understanding", action=argparse.BooleanOptionalAction,
                          help="Read a peer argument privately before responding")
    advanced.add_argument("--dialogue-acts", action=argparse.BooleanOptionalAction,
                          help="Choose a response strategy after reading")
    advanced.add_argument("--belief-revision", action=argparse.BooleanOptionalAction,
                          help="Track private commitments before choosing a dialogue act")
    advanced.add_argument("--matched-rounds", action="store_true", default=None,
                          help="Use two structured rounds without private deliberation")
    advanced.add_argument("--directory", type=Path, help="Corpus root with one directory per speaker")


def main(args):
    try:
        if not (args.live or args.resume is not None or args.list_sessions):
            args.parser.error("Starting a debate requires --live")
        store = open_sessions(args)
        if args.list_sessions:
            return
        checkpoint = None
        if args.resume is not None:
            checkpoint = RoundCheckpoint(store, args.resume)
            config = restore_options(args, checkpoint)
        else:
            options = {k: v for k, v in vars(args).items() if k in OPTIONS and v is not None}
            config = DebateConfig.for_launch(
                QUESTION if args.question is None else args.question,
                args.agents or DEFAULT_AGENTS, options)
        _run(args, config, store, checkpoint)
    except (ValueError, OSError, sqlite3.Error, RuntimeError, LookupError) as exc:
        args.parser.error(str(exc))


def _run(args, config, store, checkpoint):
    if args.transcript and config.opening_only:
        args.parser.error("Opening-only sessions have no exchange transcript")
    if args.transcript and args.transcript.exists():
        args.parser.error("Transcript already exists. Choose a new path.")
    replay = checkpoint is not None and checkpoint.debate.status == "completed"
    mode = "Saved debate replay (no model calls)" if replay else "Live"
    print(f"{mode} | {config.topology} | {config.question}")
    participants = []
    for index, key in enumerate(config.agents):
        path = args.directory / key if args.directory else corpus_path(key, config.live)
        if checkpoint is not None and args.directory is None:
            path = Path(checkpoint.debate.participants[index].corpus_id)
        print(f"{key} | {path}")
        if not path.is_dir():
            command = "ingest" if key == "mill" else "import-classics"
            raise ValueError(f"Missing corpus: {path}. Run symposion {command} --download "
                             "or specify --directory.")
        participants.append(Participant(PROFILES[key], Corpus(path)))
    client = (ModelClient(config.provider, config.model, "") if replay else
              ModelClient.configure(config.provider, config.model, live=config.live))
    if args.session is not None:
        for p in participants:
            validate_corpus(p.profile, p.corpus)
        checkpoint = create_checkpoint(args.session, store, participants, config, client)
    output = run_configured(config, participants, client, trace=args.trace,
                            checkpoint=checkpoint, resume=args.resume is not None)
    if config.topology == PRIMARY_TOPOLOGY:
        _display_exchange(args, config, checkpoint, output)
    else:
        _display_control(args, config, checkpoint, output)


def _display_exchange(args, config, checkpoint, events):
    if args.transcript:
        args.transcript.parent.mkdir(parents=True, exist_ok=True)
        with args.transcript.open("x", encoding="utf-8") as stream:
            for event in events:
                row = exchange_row(
                    event, question=config.question, provider=config.provider, live=config.live,
                    structured=config.structured_arguments, matched_rounds=config.matched_rounds,
                    termination=config.termination, belief_revision=config.belief_revision,
                    dialogue_acts=config.dialogue_acts, peer_understanding=config.peer_understanding,
                    explicit_targets=config.explicit_targets, act_responses=config.act_responses)
                print(json.dumps(row, ensure_ascii=False, sort_keys=checkpoint is not None), file=stream)

    for event in events:
        result = event.result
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
        _display_result(result, args.metrics)
        if event.termination:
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
    if any(event.result.error for event in events):
        raise SystemExit(1)


def _display_result(result, metrics):
    if metrics:
        print(json.dumps(result.metrics), file=sys.stderr)
    if result.error:
        print(f"{result.agent_id} failed: {result.error}", file=sys.stderr)
    else:
        display(result.answer, PROFILES[result.agent_id])


def _display_control(args, config, checkpoint, output):
    if config.opening_only:
        for result in output:
            _display_result(result, args.metrics)
        if any(result.error for result in output):
            raise SystemExit(1)
        return

    openings, plan, replies = output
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
            for row in two_round_rows(openings, plan, replies, question=config.question,
                                      topology=config.topology, provider=config.provider,
                                      live=config.live, matched_rounds=config.matched_rounds):
                print(json.dumps(row, ensure_ascii=False, sort_keys=checkpoint is not None), file=stream)
    if not replies or (plan and plan.error) or any(r.error for r in replies):
        raise SystemExit(1)
