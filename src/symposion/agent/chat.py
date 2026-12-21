"""Chat with Mill in memory, or replay a scripted two-turn example."""

import sys
from dataclasses import dataclass, field

from symposion.agent.actions import Answer, Read, Search
from symposion.agent.memory import select_history
from symposion.agent.dialogue import (
    QUESTION, Turn, add_dialogue_options, demo, execute_turn, setup,
)


@dataclass
class Session:
    turns: list[Turn] = field(default_factory=list)
    window_size: int | None = None

    def ask(self, question, corpus, client, *, trace=False, script=None):
        history = select_history(self.turns, self.window_size)
        if trace:
            total = len(self.turns)
            omitted = total - len(history)
            selected = f"{omitted + 1}-{total}" if history else "none"
            strategy = "full" if self.window_size is None else f"window({self.window_size})"
            print(f"Memory: {strategy} | completed: {total} | selected: {selected} | omitted: {omitted}")
        turn = execute_turn(question, corpus, client, history,
                            trace=trace, script=script)
        self.turns.append(turn)
        return turn.answer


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


def display(answer):
    print(f"\nMill > {answer.interpretation}\n\n{answer.application}")
    print(f"\n{answer.clarification}\nSources: {', '.join(answer.citations)}\n")


def configure(parser):
    add_dialogue_options(parser)
    parser.add_argument("--memory", choices=("full", "window"), default="full",
                        help="History sent to the model (default: full)")
    parser.add_argument("--window-size", type=int, metavar="K",
                        help="Previous turns to include with --memory window (default: 5)")


def main(args):
    if args.window_size is not None:
        if args.memory != "window":
            args.parser.error("--window-size requires --memory window")
        if args.window_size < 1:
            args.parser.error("--window-size must be positive")
    client, corpus = setup(args)
    session = Session(window_size=(args.window_size or 5) if args.memory == "window" else None)
    if not args.live:
        print("Scripted demo with local retrieval. Use --live for interactive chat.")
        for question, script in [(QUESTION, demo), ("What if it really is false?", follow_up)]:
            print(f"You > {question}")
            display(session.ask(question, corpus, client, trace=args.trace, script=script))
        return

    print(f"Live {client.provider}/{client.model} | {args.directory}")
    print("In-memory chat. /history shows turns, /reset clears them, /exit quits.")
    while True:
        try:
            text = input("You > ").strip()
            if not text:
                continue
            if text == "/exit":
                break
            if text == "/reset":
                session.turns.clear()
                print("History cleared.")
            elif text == "/history":
                print(f"Completed turns: {len(session.turns)}")
                for turn in session.turns:
                    print(f"You > {turn.question}")
                    display(turn.answer)
            elif text.startswith("/"):
                print("Unknown command. Try /history, /reset or /exit.")
            else:
                display(session.ask(text, corpus, client, trace=args.trace))
        except (EOFError, KeyboardInterrupt):
            print()
            break
        except (RuntimeError, ValueError, OSError) as exc:
            print(f"Turn failed and was not saved: {exc}", file=sys.stderr)
