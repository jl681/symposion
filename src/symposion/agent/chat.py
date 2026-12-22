"""Chat with Mill in an optional named session, or replay a scripted two-turn example."""

import json
import sqlite3
import sys
from contextlib import closing
from dataclasses import asdict, dataclass, field
from http.client import HTTPException
from time import monotonic

from symposion.agent.actions import Answer, Read, RecallMemory, Search
from symposion.agent.memory import select_history
from symposion.agent.intent import TaskIntent
from symposion.agent.tool_registry import ToolRegistry, tools_for
from symposion.agent.profile import AgentProfile, MILL_PROFILE
from symposion.agent.dialogue import (
    QUESTION, Turn, add_dialogue_options, demo, execute_turn, setup,
)
from symposion.agent.embedding_cache import CachedEncoder
from symposion.agent.semantic_retrieval import retrieve_memories
from symposion.models.embeddings import MultilingualE5
from symposion.agent.memory_extractor import extract_memories
from symposion.agent.storage import SessionStore
from symposion.agent.structured_memory import Memory, validate_memory
from symposion.instrumentation import Meter
from symposion.paths import ROOT

SESSION_DB = ROOT / "data/sessions/chat.sqlite3"


@dataclass
class Session:
    turns: list[Turn] = field(default_factory=list)
    window_size: int | None = None
    store: SessionStore | None = None
    structured_memory: bool = False
    recall: int = 0
    agentic: bool = False
    registry: ToolRegistry | None = field(default=None, repr=False)
    profile: AgentProfile = MILL_PROFILE
    _encoder: MultilingualE5 | None = field(default=None, init=False, repr=False)
    _local_memories: list[Memory] = field(default_factory=list, init=False)

    def __post_init__(self):
        if self.registry is None:
            self.registry = tools_for(self.profile)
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
        # A conversation-only answer can repeat earlier memory. Keep the full
        # transcript, but use only the current user text for new evidence.
        if self.agentic and not turn.answer.citations:
            turn = Turn(turn.question, Answer("", "", "", ()))
        candidates = extract_memories(turn, client, profile=self.profile)
        accepted = []
        for index, candidate in enumerate(candidates, start=1):
            try:
                memory = validate_memory(candidate, turn, turn_id=turn_id, profile=self.profile)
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

    def _recall(self, question, omitted, trace, *, intent: RecallMemory | None = None):
        if not omitted:
            if trace:
                print("Recall: no turns outside history")
            return ()
        if self._encoder is None:
            self._encoder = MultilingualE5()
        if self.store is None:
            candidates = [m for m in self._local_memories if m.turn_id <= omitted]
            hits = retrieve_memories(question, candidates, self._encoder, top_k=self.recall,
                                     intent=intent)
        else:
            # IDs are global across sessions, while omitted counts local turns.
            cutoff = self.store.turn_ids[omitted - 1]
            with closing(sqlite3.connect(self.store.path)) as db:
                cache = CachedEncoder(db, self.store.name, self._encoder.cache_key,
                                      self._encoder, through_turn=cutoff, intent=intent)
                candidates = cache.memories
                hits = retrieve_memories(question, candidates, cache, top_k=self.recall,
                                         intent=intent)
                if trace:
                    print(f"Cache hits: {cache.hits} | New vectors: {len(candidates) - cache.hits}")
        if trace:
            print(f"Recall: {len(candidates)} eligible | {len(hits)} selected")
            for hit in hits:
                m = hit.memory
                print(f"Turn ID {m.turn_id} | {m.source_field} | {m.kind.value} | {hit.score:.4f}")
        return tuple(hit.memory for hit in hits)

    def ask(self, question, corpus, client, *, trace=False, script=None, metrics=False,
            task_intent: TaskIntent | None = None):
        if task_intent is not None and not self.agentic:
            raise ValueError("Task intent requires an agentic session")
        if not metrics:
            return self._ask(question, corpus, client, client, trace, script, task_intent=task_intent)
        answer = Meter(client, agent_id=self.profile.agent_id, stage="answer")
        extraction = Meter(client, agent_id=self.profile.agent_id, stage="extraction")
        start = monotonic()
        recall_hits = []
        rejected = []
        goal = {} if task_intent is None else {"task_intent": asdict(task_intent)}

        def report_goal(check):
            goal["goal_check"] = asdict(check)

        try:
            return self._ask(question, corpus, answer, extraction, trace, script, recall_hits,
                             lambda event: rejected.append(event["code"]),
                             task_intent=task_intent, on_goal_check=report_goal)
        finally:
            print(json.dumps(dict(turn_ms=round((monotonic() - start) * 1000, 2),
                                  answer=answer.report(), extraction=extraction.report(),
                                  recall_hits=recall_hits, rejected_actions=rejected, **goal)),
                  file=sys.stderr)

    def _ask(self, question, corpus, client, extractor, trace, script, recall_hits=None,
             on_rejection=None, *, task_intent=None, on_goal_check=None):
        history = select_history(self.turns, self.window_size)
        total = len(self.turns)
        omitted = total - len(history)
        if trace:
            selected = f"{omitted + 1}-{total}" if history else "none"
            strategy = "full" if self.window_size is None else f"window({self.window_size})"
            print(f"Memory: {strategy} | completed: {total} | selected: {selected} | omitted: {omitted}")
        memories = ()

        def recall(intent=None):
            try:
                hits = self._recall(question, omitted, trace, intent=intent)
                if recall_hits is not None:
                    recall_hits.extend(dict(turn_id=m.turn_id, subject=m.subject,
                                            source_field=m.source_field) for m in hits)
                return hits
            except (ValueError, RuntimeError, OSError, sqlite3.Error) as exc:
                print(f"Recall failed. Using history only: {exc}", file=sys.stderr)
                return ()

        if self.recall and not self.agentic:
            memories = recall()
        turn = execute_turn(question, corpus, client, history, memories=memories,
                            profile=self.profile, agentic=self.agentic, registry=self.registry, on_rejection=on_rejection,
                            task_intent=task_intent, on_goal_check=on_goal_check,
                            recall=recall if self.agentic and self.recall and omitted else None,
                            trace=trace, script=script)
        turn_id = self.store.append(turn) if self.store is not None else len(self.turns) + 1
        self.turns.append(turn)
        if self.structured_memory:
            try:
                self._update_memories(turn, turn_id, extractor, trace)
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


def display(answer, profile=MILL_PROFILE):
    if not answer.citations:
        print(f"\nConversation > {answer.application}\n")
        return
    sections = (answer.interpretation, answer.application, answer.clarification)
    body = "\n\n".join(section for section in sections if section)
    print(f"\n{profile.name} > {body}\nSources: {', '.join(answer.citations)}\n")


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
