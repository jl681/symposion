"""Chat with Mill in an optional named session, or replay a scripted two-turn example."""

import sqlite3
import sys

from symposion.agent.actions import Answer, Read, Search
from symposion.agent.display import display
from symposion.agent.session import Session
from symposion.agent.dialogue import (
    QUESTION, add_dialogue_options, demo, setup,
)
from symposion.memory.storage import SessionStore
from symposion.paths import ROOT

SESSION_DB = ROOT / "data/sessions/chat.sqlite3"


def follow_up(state):
    if not state.searches:
        return Search("opinion")
    if not state.observations:
        return Read(state.searches[0].results[0].id)
    return Answer(
        "What might a false opinion teach someone who holds the truth?",
        "Mill says that silencing even a known falsehood would still be an evil.",
        "This leaves a second argument to examine. The passage states the claim "
        "but does not yet explain the harm.",
        (state.observations[0].passage_id,),
    )


def configure(parser):
    add_dialogue_options(parser)
    parser.add_argument("--agentic", action="store_true",
                        help="Let the live policy choose conversation or corpus tools and optional recall")
    parser.add_argument("--metrics", action="store_true", help="Print per-turn usage to stderr")
    parser.add_argument("--recall", type=int, metavar="K",
                        help="Send up to K older memory quotes per step (--live --memory window)")
    parser.add_argument("--structured-memory", action="store_true",
                        help="Extract memories after each completed turn (one extra live call)")
    parser.add_argument("--session", metavar="NAME",
                        help="Save and resume a named local SQLite session (--live only)")
    parser.add_argument("--memory", choices=("full", "window"), default="full",
                        help="History sent to the model (default: full)")
    parser.add_argument("--window-size", type=int, metavar="K",
                        help="Previous turns to include with --memory window (default: 5)")


def main(args):
    if args.agentic and not args.live:
        args.parser.error("--agentic requires --live")
    if args.recall is not None:
        if args.recall < 1 or not args.live or args.memory != "window":
            args.parser.error("--recall requires a positive K and --live --memory window")
    if args.window_size is not None:
        if args.memory != "window":
            args.parser.error("--window-size requires --memory window")
        if args.window_size < 1:
            args.parser.error("--window-size must be positive")
    if args.session is not None and not args.live:
        args.parser.error("--session requires --live")
    if args.structured_memory and not args.live:
        args.parser.error("--structured-memory requires --live")
    client, corpus = setup(args)
    window_size = (args.window_size or 5) if args.memory == "window" else None
    try:
        store = SessionStore(SESSION_DB, args.session.strip()) if args.session is not None else None
        session = Session(window_size=window_size, store=store, structured_memory=args.structured_memory,
                          recall=args.recall or 0, agentic=args.agentic)
    except (sqlite3.Error, OSError, ValueError) as exc:
        args.parser.error(f"Cannot open session: {exc}")
    if not args.live:
        print("Scripted demo with local retrieval. Use --live for interactive chat.")
        for question, script in [(QUESTION, demo), ("What if it really is false?", follow_up)]:
            print(f"You > {question}")
            display(session.ask(question, corpus, client, trace=args.trace, script=script,
                                metrics=args.metrics))
        return

    print(f"Live {client.provider}/{client.model} | {args.directory}")
    if store:
        print(f"Session {store.name!r} | {len(session.turns)} turns | {store.path}")
    else:
        print("In-memory chat.")
    if args.agentic and args.recall:
        print(f"On-demand recall enabled. Up to {args.recall} older excerpts per turn.")
    elif args.recall:
        print(f"Recall enabled. Up to {args.recall} older excerpts sent to the model per step.")
    if args.structured_memory:
        print("Structured memory enabled. One extra model call per completed turn.")
    print("/history shows turns, /memory shows excerpts, /reset clears both, /exit quits.")
    while True:
        try:
            text = input("You > ").strip()
            if not text:
                continue
            if text == "/exit":
                break
            if text == "/reset":
                if store and session.turns:
                    if input("Delete this session's saved turns and memories? Type yes: ").strip() != "yes":
                        print("History unchanged.")
                        continue
                session.reset()
                print("History cleared.")
            elif text == "/memory":
                memories = session.memories
                print(f"Structured memories: {len(memories)}")
                for m in memories:
                    print(f"Turn ID {m.turn_id} [{m.speaker}/{m.source_field}] "
                          f"{m.kind.value} | {m.subject} | {m.commitment.value} | {m.quote}")
            elif text == "/history":
                print(f"Completed turns: {len(session.turns)}")
                for turn in session.turns:
                    print(f"You > {turn.question}")
                    display(turn.answer)
            elif text.startswith("/"):
                print("Unknown command. Try /history, /reset or /exit.")
            else:
                display(session.ask(text, corpus, client, trace=args.trace, metrics=args.metrics))
        except (EOFError, KeyboardInterrupt):
            print()
            break
        except (RuntimeError, ValueError, OSError, sqlite3.Error) as exc:
            print(f"Changes not saved: {exc}", file=sys.stderr)
