"""Chat with Mill in an optional named session, or replay a scripted two-turn example."""

import sqlite3
import sys
from dataclasses import dataclass, field
from http.client import HTTPException

from symposion.agent.actions import Answer, Read, Search
from symposion.agent.memory import select_history
from symposion.agent.dialogue import (
    QUESTION, Turn, add_dialogue_options, demo, execute_turn, setup,
)
from symposion.agent.memory_extractor import extract_memories
from symposion.agent.storage import SessionStore
from symposion.agent.structured_memory import Memory, validate_memory
from symposion.paths import ROOT

SESSION_DB = ROOT / "data/sessions/chat.sqlite3"


@dataclass
class Session:
    turns: list[Turn] = field(default_factory=list)
    window_size: int | None = None
    store: SessionStore | None = None
    structured_memory: bool = False
    _local_memories: list[Memory] = field(default_factory=list, init=False)

    def __post_init__(self):
        if self.store is not None:
            self.turns = self.store.load()

    def reset(self):
        if self.store is not None:
            self.store.clear()
        self.turns.clear()
        self._local_memories.clear()

    @property
    def memories(self) -> list[Memory]:
        if self.store is not None:
            return self.store.load_memories()
        return list(self._local_memories)

    def _update_memories(self, turn, turn_id, client, trace):
        candidates = extract_memories(turn, client)
        accepted = []
        for index, candidate in enumerate(candidates, start=1):
            try:
                memory = validate_memory(candidate, turn, turn_id=turn_id)
            except ValueError as exc:
                print(f"Rejected memory {index}: {exc}", file=sys.stderr)
                continue
            if memory not in accepted:
                accepted.append(memory)
        if accepted:
            if self.store is None:
                self._local_memories.extend(accepted)
            else:
                self.store.save_memories(turn_id, accepted)
        if trace:
            print(f"Turn ID {turn_id} | candidates: {len(candidates)} | accepted: {len(accepted)}")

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
        turn_id = self.store.append(turn) if self.store is not None else len(self.turns) + 1
        self.turns.append(turn)
        if self.structured_memory:
            try:
                self._update_memories(turn, turn_id, client, trace)
            except (ValueError, RuntimeError, OSError, HTTPException, sqlite3.Error) as exc:
                print(f"Turn retained. Memory update failed: {exc}", file=sys.stderr)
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
    parser.add_argument("--structured-memory", action="store_true",
                        help="Extract memories after each completed turn (one extra live call)")
    parser.add_argument("--session", metavar="NAME",
                        help="Save and resume a named local SQLite session (--live only)")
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
    if args.session is not None and not args.live:
        args.parser.error("--session requires --live")
    if args.structured_memory and not args.live:
        args.parser.error("--structured-memory requires --live")
    client, corpus = setup(args)
    window_size = (args.window_size or 5) if args.memory == "window" else None
    try:
        store = SessionStore(SESSION_DB, args.session.strip()) if args.session is not None else None
        session = Session(window_size=window_size, store=store, structured_memory=args.structured_memory)
    except (sqlite3.Error, OSError, ValueError) as exc:
        args.parser.error(f"Cannot open session: {exc}")
    if not args.live:
        print("Scripted demo with local retrieval. Use --live for interactive chat.")
        for question, script in [(QUESTION, demo), ("What if it really is false?", follow_up)]:
            print(f"You > {question}")
            display(session.ask(question, corpus, client, trace=args.trace, script=script))
        return

    print(f"Live {client.provider}/{client.model} | {args.directory}")
    if store:
        print(f"Session {store.name!r} | {len(session.turns)} turns | {store.path}")
    else:
        print("In-memory chat.")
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
                display(session.ask(text, corpus, client, trace=args.trace))
        except (EOFError, KeyboardInterrupt):
            print()
            break
        except (RuntimeError, ValueError, OSError, sqlite3.Error) as exc:
            print(f"Changes not saved: {exc}", file=sys.stderr)
