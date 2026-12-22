"""Run independent philosophical openings on a common question."""

import json
import sys
from pathlib import Path

from symposion.agent.actions import Answer, Read, Search
from symposion.agent.display import display
from symposion.agent.profile import EPICTETUS_PROFILE, EPICURUS_PROFILE, MILL_PROFILE
from symposion.knowledge.corpus import Corpus
from symposion.mas.independent import Participant, run_independent
from symposion.models.client import ModelClient, add_model_options
from symposion.paths import PACKAGE, ROOT


PROFILES = {p.agent_id: p for p in (EPICTETUS_PROFILE, EPICURUS_PROFILE, MILL_PROFILE)}
QUESTION = "Can a perfectly virtuous person be happy despite lifelong suffering?"


def demo(state):
    """Exercise real retrieval without simulating a model's philosophical judgment."""
    if not state.searches:
        return Search("pain")
    if not state.observations:
        hits = state.searches[0].results
        if not hits:
            raise ValueError("The scripted demo requires a passage matching 'pain'")
        return Read(hits[0].id)
    passage = state.observations[0]
    return Answer("", f"Scripted retrieval preview: {passage.text}", "", (passage.passage_id,))


def configure(parser):
    add_model_options(parser)
    parser.add_argument("question", nargs="?", default=QUESTION)
    parser.add_argument("--agents", nargs="+", choices=PROFILES, default=["epictetus", "epicurus"])
    parser.add_argument("--topology", choices=["independent"], default="independent")
    parser.add_argument("--directory", type=Path, help="Corpus root with one directory per agent ID")
    parser.add_argument("--metrics", action="store_true", help="Write per-agent metrics to stderr")
    parser.add_argument("--trace", action="store_true", help="Show model requests and tool schemas")
    parser.add_argument("--live", action="store_true", help="Generate openings using the model API")


def main(args):
    if not args.live and args.question != QUESTION:
        args.parser.error("Custom questions require --live. The offline preview searches for 'pain'.")
    if not args.live and "mill" in args.agents:
        args.parser.error("The offline preview supports Epictetus and Epicurus only.")
    mode = "Live" if args.live else "Scripted retrieval preview (no model calls)"
    print(f"{mode} | {args.topology} | {args.question}")
    try:
        participants = []
        for key in args.agents:
            root = args.directory or PACKAGE / "data"
            if args.live and args.directory is None:
                root = ROOT / "data/processed"
                if key != "mill":
                    root = root / "classics"
            path = root / key
            print(f"{key} | {path}")
            if not path.is_dir():
                command = "ingest" if key == "mill" else "import-classics"
                raise ValueError(f"Missing corpus: {path}. Run symposion {command} --download "
                                 "or specify --directory.")
            participants.append(Participant(PROFILES[key], Corpus(path)))
        client = ModelClient.configure(args.provider, args.model, live=args.live)
        results = run_independent(args.question, participants, client, trace=args.trace,
                                  script=None if args.live else demo)
    except (ValueError, OSError) as exc:
        args.parser.error(str(exc))

    for result in results:
        if args.metrics:
            print(json.dumps(result.metrics), file=sys.stderr)
        if result.error:
            print(f"{result.agent_id} failed: {result.error}", file=sys.stderr)
        else:
            display(result.answer, PROFILES[result.agent_id])
    if any(r.error for r in results):
        raise SystemExit(1)
