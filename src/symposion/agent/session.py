"""Maintain one conversation's turns, history window and structured memories."""

import json
import sqlite3
import sys
from contextlib import closing
from dataclasses import asdict, dataclass, field
from http.client import HTTPException
from time import monotonic

from symposion.agent.dialogue import execute_turn
from symposion.agent.intent import TaskIntent
from symposion.agent.tool_registry import ToolRegistry, tools_for
from symposion.domain.profile import AgentProfile, MILL_PROFILE
from symposion.domain.turn import Answer, Turn
from symposion.instrumentation import Meter
from symposion.memory.embedding_cache import CachedEncoder
from symposion.memory.extraction import extract_memories
from symposion.memory.history import select_history
from symposion.memory.intent import RecallMemory
from symposion.memory.retrieval import retrieve_memories
from symposion.memory.storage import SessionStore
from symposion.memory.structured import Memory, validate_memory
from symposion.models.embeddings import MultilingualE5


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
            task_intent: TaskIntent | None = None, inbox=(), agent_context=None,
            on_correction=None, reading=None, decision=None, revision=None):
        options = dict(trace=trace, script=script, task_intent=task_intent, inbox=inbox,
                       agent_context=agent_context, decision=decision, revision=revision,
                       reading=reading, on_correction=on_correction)
        if not metrics:
            turn = self.prepare_turn(question, corpus, client, **options)
            return self.commit_turn(turn, client, trace=trace)
        answer = Meter(client, agent_id=self.profile.agent_id, stage="answer")
        extraction = Meter(client, agent_id=self.profile.agent_id, stage="extraction")
        start = monotonic()
        recall_hits = []
        rejected = []
        goal = {} if task_intent is None else {"task_intent": asdict(task_intent)}

        def report_goal(check):
            goal["goal_check"] = asdict(check)

        try:
            turn = self.prepare_turn(question, corpus, answer, recall_hits=recall_hits,
                                     on_rejection=lambda event: rejected.append(event["code"]),
                                     on_goal_check=report_goal, **options)
            return self.commit_turn(turn, extraction, trace=trace)
        finally:
            print(json.dumps(dict(turn_ms=round((monotonic() - start) * 1000, 2),
                                  answer=answer.report(), extraction=extraction.report(),
                                  recall_hits=recall_hits, rejected_actions=rejected, **goal)),
                  file=sys.stderr)

    def prepare_turn(self, question, corpus, client, *, trace=False, script=None, recall_hits=None,
                     on_rejection=None, task_intent=None, on_goal_check=None, inbox=(), agent_context=None,
                     on_correction=None, reading=None, decision=None, revision=None) -> Turn:
        """Generate a candidate without appending history or extracting memories."""
        if agent_context is not None:
            agent_context.check(question, self.profile.agent_id)
            if inbox:
                raise ValueError("Supply the inbox through AgentContext only")
        if task_intent is not None and not self.agentic:
            raise ValueError("Task intent requires an agentic session")
        window_size = self.window_size
        if agent_context is not None:
            window_size = agent_context.history_window(window_size)
        history = select_history(self.turns, window_size)
        total = len(self.turns)
        omitted = total - len(history)
        if trace:
            selected = f"{omitted + 1}-{total}" if history else "none"
            strategy = "full" if window_size is None else f"window({window_size})"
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
                            task_intent=task_intent, on_goal_check=on_goal_check, inbox=inbox, agent_context=agent_context,
                            decision=decision, revision=revision, reading=reading, on_correction=on_correction,
                            recall=recall if self.agentic and self.recall and omitted else None,
                            trace=trace, script=script)
        return turn

    def commit_turn(self, turn: Turn, extractor, *, trace=False):
        """Save a completed turn before any optional memory extraction."""
        turn_id = self.store.append(turn) if self.store is not None else len(self.turns) + 1
        self.turns.append(turn)
        if self.structured_memory:
            try:
                self._update_memories(turn, turn_id, extractor, trace)
            except (ValueError, RuntimeError, OSError, HTTPException, sqlite3.Error) as exc:
                print(f"Turn retained. Memory update failed: {exc}", file=sys.stderr)
        return turn.answer
