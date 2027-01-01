"""Persist a complete debate round after model calls and before public delivery."""

import json
from contextlib import closing
from dataclasses import replace

from symposion.mas.persistence.memory_checkpoint import insert_memories, memory_rows
from symposion.mas.persistence.serialization import PrivateTurn, dumps, loads
from symposion.mas.persistence.storage import DebateStore


class RoundCheckpoint:
    def __init__(self, store: DebateStore, name: str):
        self.store = store
        self.debate = store.load(name)

    def _check_position(self, db, round_id):
        row = db.execute("""
            SELECT d.status, COALESCE(MAX(r.round_id), 0) AS last_round
            FROM debates d LEFT JOIN debate_rounds r ON d.debate_id = r.debate_id
            WHERE d.user_id = ? AND d.debate_id = ? GROUP BY d.debate_id
        """, (self.store.user_id, self.debate.debate_id)).fetchone()
        if row is None or row["status"] != "running" or row["last_round"] != round_id - 1:
            raise RuntimeError("Debate checkpoint is stale or no longer running")

    def check_position(self, round_id):
        """Avoid model calls for a known stale writer. Recheck under the write lock."""
        with closing(self.store._connect()) as db:
            self._check_position(db, round_id)

    def restore(self, runtime):
        """Read one consistent snapshot, including the catalog and all child records."""
        from symposion.mas.persistence.restoration import restore_rounds

        with closing(self.store._connect()) as db:
            db.execute("BEGIN")
            debate = self.store._load(db, self.debate.name)
            if debate != replace(self.debate, status=debate.status) or debate.debate_id != runtime.debate_id:
                raise RuntimeError("Debate changed before restoration")
            return restore_rounds(db, debate, runtime)

    def commit(self, batch, published, previous_beliefs, chair_plan, final, fingerprints, options,
               memories, traces):
        debate = self.debate
        ids = tuple(p.profile.agent_id for p in debate.participants)
        if (not batch.complete or tuple(r.agent_id for r in batch.results) != ids
                or tuple(c.agent_id for c in batch.contexts) != ids
                or len(batch.messages) != len(ids)):
            raise ValueError("Expected a complete round for the stored roster")
        first = batch.contexts[0]
        n = first.round_id
        if any(c.question != debate.question or c.round_id != n or c.stage != first.stage
               for c in batch.contexts):
            raise ValueError("Inconsistent round contexts")
        public = tuple(m for m in batch.messages if m is not None)
        exchange = debate.topology == "decentralized" or (debate.topology != "independent" and n == 1)
        if (len(public) != (len(ids) if exchange else 0)
                or any(m.round_id != n or m.sender_id != actor for actor, m in zip(ids, public))
                or tuple(m for m in published if m.round_id == n) != public):
            raise ValueError("Incomplete round publications")
        snapshot = debate.memory_access(n + 1, published)
        records = memory_rows(snapshot, memories)

        # Validate the same representation that restoration will read before taking the lock.
        selecting = first.stage == "response" and (options or {}).get("explicit_targets")
        if set(batch.target_selections) != (set(ids) if selecting else set()):
            raise ValueError("Missing or unexpected target selections")
        turns = []
        for result in batch.results:
            actor = result.agent_id
            after = batch.beliefs_after[actor] if batch.beliefs_after is not None else None
            payload = dumps(PrivateTurn(debate.question, result, after, traces.get(actor),
                                        batch.target_selections.get(actor)))
            loads(payload, PrivateTurn, messages=published if public else (),
                  previous_beliefs=previous_beliefs.get(actor) if previous_beliefs else None)
            turns.append((debate.debate_id, n, actor, payload))

        coordination = {"version": 3, "chair": None, "termination": None,
                        "corpora": fingerprints, "exchange_options": options}
        for key, state in (("chair", chair_plan), ("termination", batch.termination)):
            if state is not None:
                payload = dumps(state)
                loads(payload, type(state), messages=published)
                coordination[key] = json.loads(payload)
        tasks = chair_plan.messages if chair_plan else ()
        messages = [(debate.debate_id, n, m.id, m.sender_id, dumps(m)) for m in public + tasks]
        state_json = json.dumps(coordination, ensure_ascii=False, allow_nan=False)

        with closing(self.store._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            self._check_position(db, n)
            db.execute("""
                INSERT INTO debate_rounds (debate_id, round_id, stage, orchestration_state)
                VALUES (?, ?, ?, ?)
            """, (debate.debate_id, n, first.stage, state_json))
            db.executemany("""
                INSERT INTO debate_turns (debate_id, round_id, agent_id, payload)
                VALUES (?, ?, ?, ?)
            """, turns)
            db.executemany("""
                INSERT INTO debate_messages (debate_id, committed_round, message_id, sender_id, payload)
                VALUES (?, ?, ?, ?, ?)
            """, messages)
            insert_memories(db, records)
            if final:
                db.execute("UPDATE debates SET status = 'completed' WHERE debate_id = ?",
                           (debate.debate_id,))
