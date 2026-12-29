"""Chat with Mill using in-memory history and fresh corpus evidence each turn."""

import sys

from symposion.agent.actions import Answer, Read, Search
from symposion.agent.dialogue import QUESTION, add_dialogue_options, demo, setup
from symposion.agent.display import display
from symposion.agent.session import Session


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
    parser.add_argument("--metrics", action="store_true", help="Print per-turn usage to stderr")
    parser.add_argument("--window-size", type=int, metavar="K",
                        help="Include the last K completed turns in each request (default: all)")


def main(args):
    if args.window_size is not None and args.window_size < 1:
        args.parser.error("--window-size must be positive")
    client, corpus = setup(args)
    session = Session(window_size=args.window_size)
    if not args.live:
        print("Scripted demo with local retrieval. Use --live for interactive chat.")
        for question, script in [(QUESTION, demo), ("What if it really is false?", follow_up)]:
            print(f"You > {question}")
            display(session.ask(question, corpus, client, trace=args.trace, script=script,
                                metrics=args.metrics))
        return

    print(f"Live {client.provider}/{client.model} | {args.directory}")
    print("History lasts until exit. /history shows turns, /reset clears them, /exit quits.")
    while True:
        try:
            text = input("You > ").strip()
            if not text:
                continue
            if text == "/exit":
                break
            if text == "/reset":
                session.reset()
                print("History cleared.")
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
        except (RuntimeError, ValueError, OSError) as exc:
            print(f"Turn not saved: {exc}", file=sys.stderr)
