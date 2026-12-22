"""Persist completed dialogue turns in a named local SQLite session."""

import json
import sqlite3
from contextlib import closing
from pathlib import Path

from symposion.agent.actions import Answer
from symposion.agent.dialogue import Turn
from symposion.agent.structured_memory import Commitment, Memory, MemoryKind

SCHEMA = """
CREATE TABLE IF NOT EXISTS turns (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session TEXT NOT NULL,
    question TEXT NOT NULL,
    clarification TEXT NOT NULL,
    interpretation TEXT NOT NULL,
    application TEXT NOT NULL,
    citations TEXT NOT NULL
)
"""


MEMORY_SCHEMA = """
CREATE TABLE IF NOT EXISTS memories (
    id INTEGER PRIMARY KEY,
    turn_id INTEGER NOT NULL REFERENCES turns(id) ON DELETE CASCADE,
    kind TEXT NOT NULL,
    quote TEXT NOT NULL,
    subject TEXT NOT NULL,
    commitment TEXT NOT NULL,
    source_field TEXT NOT NULL,
    UNIQUE(turn_id, kind, subject, commitment, source_field, quote)
)
"""


EMBEDDING_SCHEMA = """
CREATE TABLE IF NOT EXISTS memory_embeddings (
    memory_id INTEGER NOT NULL REFERENCES memories(id) ON DELETE CASCADE,
    encoder TEXT NOT NULL,
    quote_hash BLOB NOT NULL,
    dimension INTEGER NOT NULL CHECK (dimension > 0),
    embedding BLOB NOT NULL CHECK (length(embedding) = dimension * 4),
    PRIMARY KEY (memory_id, encoder)
)
"""


def read_memory_rows(db: sqlite3.Connection, name: str, *,
                     through_turn: int | None = None) -> list[tuple[int, Memory]]:
    """Read one session using the caller's connection, including read-only connections."""
    rows = db.execute("""
        SELECT m.id, m.turn_id, m.kind, m.quote, m.subject, m.commitment, m.source_field
        FROM memories AS m JOIN turns AS t ON t.id = m.turn_id
        WHERE t.session = ? AND (? IS NULL OR t.id <= ?) ORDER BY t.id, m.id
    """, (name, through_turn, through_turn)).fetchall()
    return [(mid, Memory(key, MemoryKind(kind), quote, subject, Commitment(commitment), field))
            for mid, key, kind, quote, subject, commitment, field in rows]


def read_memories(db: sqlite3.Connection, name: str) -> list[Memory]:
    return [memory for _, memory in read_memory_rows(db, name)]


class SessionStore:
    def __init__(self, path: Path, name: str):
        if not name.strip():
            raise ValueError("Session name cannot be blank")
        self.path = path
        self.name = name
        self.turn_ids: list[int] = []
        path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as db:
            db.execute(SCHEMA)
            db.execute(MEMORY_SCHEMA)
            db.execute(EMBEDDING_SCHEMA)
            db.execute("CREATE INDEX IF NOT EXISTS by_session ON turns(session, id)")

    @property
    def last_id(self):
        return self.turn_ids[-1] if self.turn_ids else None

    def _connect(self):
        db = sqlite3.connect(self.path)
        db.execute("PRAGMA foreign_keys = ON")
        return db

    def load(self) -> list[Turn]:
        with closing(self._connect()) as db:
            rows = db.execute("""
                SELECT id, question, clarification, interpretation, application, citations
                FROM turns WHERE session = ? ORDER BY id
            """, (self.name,)).fetchall()
        turns = []
        for _, question, clarification, interpretation, application, raw in rows:
            keys = json.loads(raw)
            if (not isinstance(keys, list) or not all(isinstance(k, str) for k in keys)
                    or (not keys and (clarification or interpretation or not application.strip()))):
                raise ValueError("Invalid stored citations")
            answer = Answer(clarification, interpretation, application, tuple(keys))
            turns.append(Turn(question, answer))
        self.turn_ids = [row[0] for row in rows]
        return turns

    def _begin_write(self, db):
        # Do not append to or erase a conversation changed by another process.
        db.execute("BEGIN IMMEDIATE")
        latest, = db.execute("SELECT MAX(id) FROM turns WHERE session = ?", (self.name,)).fetchone()
        if latest != self.last_id:
            raise RuntimeError("Session changed elsewhere. Reopen it before continuing.")

    def append(self, turn: Turn) -> int:
        answer = turn.answer
        with closing(self._connect()) as db, db:
            self._begin_write(db)
            cursor = db.execute("""
                INSERT INTO turns (session, question, clarification, interpretation, application, citations)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (self.name, turn.question, answer.clarification, answer.interpretation,
                  answer.application, json.dumps(answer.citations)))
            new_id = cursor.lastrowid
        self.turn_ids.append(new_id)
        return new_id

    def save_memories(self, turn_id: int, memories: list[Memory]):
        """Commit one turn's validated excerpts without holding a lock during extraction."""
        if any(m.turn_id != turn_id for m in memories):
            raise ValueError("Mismatched memory turn ID")
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            parent = db.execute("SELECT 1 FROM turns WHERE id = ? AND session = ?",
                                (turn_id, self.name)).fetchone()
            if not parent:
                raise ValueError("Source turn missing from this session")
            db.executemany("""
                INSERT INTO memories (turn_id, kind, quote, subject, commitment, source_field)
                VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT DO NOTHING
            """, [(turn_id, m.kind.value, m.quote, m.subject, m.commitment.value, m.source_field)
                  for m in memories])

    def load_memories(self) -> list[Memory]:
        with closing(self._connect()) as db:
            return read_memories(db, self.name)

    def clear(self):
        with closing(self._connect()) as db, db:
            self._begin_write(db)
            db.execute("DELETE FROM turns WHERE session = ?", (self.name,))
        self.turn_ids.clear()
