"""Persist completed dialogue turns in a named local SQLite session."""

import json
import sqlite3
from contextlib import closing
from pathlib import Path

from symposion.agent.actions import Answer
from symposion.agent.dialogue import Turn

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


class SessionStore:
    def __init__(self, path: Path, name: str):
        if not name.strip():
            raise ValueError("Session name cannot be blank")
        self.path = path
        self.name = name
        self.last_id = None
        path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(path)) as db:
            db.execute(SCHEMA)
            db.execute("CREATE INDEX IF NOT EXISTS by_session ON turns(session, id)")

    def load(self) -> list[Turn]:
        with closing(sqlite3.connect(self.path)) as db:
            rows = db.execute("""
                SELECT id, question, clarification, interpretation, application, citations
                FROM turns WHERE session = ? ORDER BY id
            """, (self.name,)).fetchall()
        turns = []
        for _, question, clarification, interpretation, application, raw in rows:
            keys = json.loads(raw)
            if not isinstance(keys, list) or not keys or not all(isinstance(k, str) for k in keys):
                raise ValueError("Invalid stored citations")
            answer = Answer(clarification, interpretation, application, tuple(keys))
            turns.append(Turn(question, answer))
        self.last_id = rows[-1][0] if rows else None
        return turns

    def _begin_write(self, db):
        # Do not append to or erase a conversation changed by another process.
        db.execute("BEGIN IMMEDIATE")
        latest, = db.execute("SELECT MAX(id) FROM turns WHERE session = ?", (self.name,)).fetchone()
        if latest != self.last_id:
            raise RuntimeError("Session changed elsewhere. Reopen it before continuing.")

    def append(self, turn: Turn):
        answer = turn.answer
        with closing(sqlite3.connect(self.path)) as db, db:
            self._begin_write(db)
            cursor = db.execute("""
                INSERT INTO turns (session, question, clarification, interpretation, application, citations)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (self.name, turn.question, answer.clarification, answer.interpretation,
                  answer.application, json.dumps(answer.citations)))
            new_id = cursor.lastrowid
        self.last_id = new_id

    def clear(self):
        with closing(sqlite3.connect(self.path)) as db, db:
            self._begin_write(db)
            db.execute("DELETE FROM turns WHERE session = ?", (self.name,))
        self.last_id = None
