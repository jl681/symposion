"""Run a Mill dialogue turn with search, selective reading and citations."""

import json
from pathlib import Path
from dataclasses import asdict

from symposion.agent.actions import Answer, Read, Search
from symposion.agent.runtime import run
from symposion.agent.state import State
from symposion.paths import ROOT
from symposion.knowledge.corpus import Corpus, DATA
from symposion.agent.policy import INSTRUCTIONS, parse_action, tool
from symposion.models.client import ModelClient, add_model_options

QUESTION = "Can we justify suppressing an opinion because we are sure it is false?"
STEPS = 6
GUIDANCE = INSTRUCTIONS + """
Call exactly one function once. Never send parallel calls.
Search Mill's English corpus with short English keywords even for non-English
questions. Change terms after empty results. Never repeat a query or passage.
Read relevant candidates. Cite one or more distinct IDs from observations only.
If a reading is inconclusive, say so. Reserve a step for the final answer."""


def build_request(state: State, model: str):
    context = asdict(state)
    context["steps_left"] = STEPS - state.step + 1
    tools = [tool("search", "Find candidate passages using English keywords.", {
        "query": {"type": "string"},
    })]
    if state.unread_ids:
        tools.append(tool("read", "Read a previously discovered passage.", {
            "passage_id": {"type": "string", "enum": sorted(state.unread_ids)},
        }))
    if state.read_ids:
        tools.append(tool("answer", "Submit a response with supporting passage IDs.", {
            "clarification": {"type": "string"},
            "interpretation": {"type": "string"},
            "application": {"type": "string"},
            "citations": {"type": "array", "items": {
                "type": "string", "enum": sorted(state.read_ids),
            }},
        }))
    return {
        "model": model,
        "messages": [
            {"role": "system", "content": GUIDANCE},
            {"role": "user", "content": json.dumps(context, ensure_ascii=False)},
        ],
        "tools": tools, "tool_choice": "required", "parallel_tool_calls": False,
    }


def demo(state: State):
    """Scripted decisions using actual search results from the bundled corpus."""
    if not state.searches:
        return Search("opinion")
    if not state.observations:
        return Read(state.searches[0].results[0].id)
    if len(state.searches) == 1:
        return Search("infallible")
    if len(state.observations) == 1:
        return Read(state.searches[1].results[0].id)
    return Answer(
        "Who gets to decide whether the opinion is false?",
        "Mill distinguishes the risk of error from the harm of silencing even a false opinion.",
        "Confidence alone cannot justify suppression. The decision makers may be wrong.",
        tuple(sorted(state.read_ids)),
    )


def configure(parser):
    parser.add_argument("question", nargs="?", default=QUESTION)
    add_model_options(parser)
    parser.add_argument("--directory", type=Path, help="Corpus directory")
    parser.add_argument("--live", action="store_true", help="Use the configured model API")
    parser.add_argument("--trace", action="store_true", help="Show context and tool schemas")


def main(args):
    parser = args.parser
    try:
        client = ModelClient.configure(args.provider, args.model, live=args.live)
    except ValueError as exc:
        parser.error(str(exc))
    full = ROOT / "data/processed/mill"
    if args.directory is None:
        args.directory = full if args.live and full.is_dir() else DATA
    if not args.live and args.question != QUESTION:
        parser.error("Custom questions require --live")
    if not args.live and args.directory != DATA:
        parser.error("The scripted demo requires the bundled samples. Use --live for custom corpora.")
    corpus = Corpus(args.directory)
    print(f"Live {client.provider}/{client.model} | {args.directory}" if args.live else "Offline scripted demo", args.question, sep=" | ")

    def decide(state):
        request = build_request(state, client.model)
        if args.trace:
            print(json.dumps(client.prepare(request), ensure_ascii=False, indent=2))
        action = (
            parse_action(client.complete(request), retrieval=True, trace=args.trace)
            if args.live else demo(state)
        )
        names = [t["function"]["name"] for t in request["tools"]]
        print(f"Step {state.step} {names} -> {action if not isinstance(action, Answer) else 'Answer'}")
        return action

    try:
        _, answer = run(args.question, decide, corpus, max_steps=STEPS)
    except (RuntimeError, ValueError, OSError) as exc:
        parser.exit(1, f"Stopped: {exc}\n")
    print(json.dumps(asdict(answer), ensure_ascii=False, indent=2))
