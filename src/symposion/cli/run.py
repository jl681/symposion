"""Run a philosophical dialogue turn with search, selective reading and citations."""

import json
from dataclasses import asdict
from pathlib import Path

from symposion.agent.dialogue import execute_turn
from symposion.knowledge.corpus import Corpus
from symposion.models.client import ModelClient, add_model_options
from symposion.paths import DATA, ROOT

QUESTION = "Can we justify suppressing an opinion because we are sure it is false?"


def add_dialogue_options(parser):
    add_model_options(parser)
    parser.add_argument("--directory", type=Path, help="Corpus directory")
    parser.add_argument("--live", action="store_true", required=True, help="Use the configured model API")
    parser.add_argument("--trace", action="store_true", help="Show context and tool schemas")


def configure(parser):
    parser.add_argument("question", nargs="?", default=QUESTION)
    add_dialogue_options(parser)


def setup(args):
    parser = args.parser
    try:
        client = ModelClient.configure(args.provider, args.model, live=True)
    except ValueError as exc:
        parser.error(str(exc))
    full = ROOT / "data/processed/mill"
    if args.directory is None:
        args.directory = full if full.is_dir() else DATA
    try:
        return client, Corpus(args.directory)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))


def main(args):
    client, corpus = setup(args)
    print(f"Live {client.provider}/{client.model} | {args.directory} | {args.question}")
    try:
        turn = execute_turn(args.question, corpus, client, trace=args.trace)
    except (RuntimeError, ValueError, OSError) as exc:
        args.parser.exit(1, f"Stopped: {exc}\n")
    print(json.dumps(asdict(turn.answer), ensure_ascii=False, indent=2))
