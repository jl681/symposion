"""SQLite catalog for named debates. Child rows inherit the user via a unique debate ID."""

import json
import sqlite3
from contextlib import closing
from dataclasses import asdict, dataclass
from pathlib import Path
from uuid import uuid4

from symposion.domain.profile import AgentProfile
from symposion.mas.memory.ownership import MemoryAccess


SCHEMA = """
BEGIN IMMEDIATE;
CREATE TABLE IF NOT EXISTS debates (
    debate_id TEXT PRIMARY KEY NOT NULL,
    user_id TEXT NOT NULL,
    name TEXT NOT NULL,
    question TEXT NOT NULL,
    topology TEXT NOT NULL CHECK (topology IN ('independent','decentralized','centralized','hybrid')),
    config TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'running' CHECK (status IN ('running','paused','completed')),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (user_id, name)
);

CREATE TABLE IF NOT EXISTS debate_participants (
    debate_id TEXT NOT NULL REFERENCES debates ON DELETE CASCADE,
    agent_id TEXT NOT NULL,
    position INTEGER NOT NULL CHECK (position >= 0),
    profile TEXT NOT NULL,
    corpus_id TEXT NOT NULL,
    PRIMARY KEY (debate_id, agent_id),
    UNIQUE (debate_id, position)
);

CREATE TABLE IF NOT EXISTS debate_rounds (
    debate_id TEXT NOT NULL REFERENCES debates ON DELETE CASCADE,
    round_id INTEGER NOT NULL CHECK (round_id > 0),
    stage TEXT NOT NULL,
    orchestration_state TEXT NOT NULL,
    committed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (debate_id, round_id)
);

CREATE TABLE IF NOT EXISTS debate_turns (
    debate_id TEXT NOT NULL,
    round_id INTEGER NOT NULL,
    agent_id TEXT NOT NULL,
    payload TEXT NOT NULL,
    PRIMARY KEY (debate_id, round_id, agent_id),
    FOREIGN KEY (debate_id, round_id) REFERENCES debate_rounds ON DELETE CASCADE,
    FOREIGN KEY (debate_id, agent_id) REFERENCES debate_participants ON DELETE CASCADE
);

-- Chair assignments refer to the opening round but may be committed with the response.
CREATE TABLE IF NOT EXISTS debate_messages (
    debate_id TEXT NOT NULL,
    committed_round INTEGER NOT NULL,
    message_id TEXT NOT NULL,
    sender_id TEXT NOT NULL,
    speaker_id TEXT GENERATED ALWAYS AS (NULLIF(sender_id, 'chair')) VIRTUAL,
    payload TEXT NOT NULL,
    PRIMARY KEY (debate_id, message_id),
    FOREIGN KEY (debate_id, speaker_id) REFERENCES debate_participants ON DELETE CASCADE,
    FOREIGN KEY (debate_id, committed_round) REFERENCES debate_rounds ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS debate_memories (
    debate_id TEXT NOT NULL,
    memory_id TEXT NOT NULL,
    round_id INTEGER NOT NULL,
    private_agent_id TEXT,
    kind TEXT NOT NULL,
    author_id TEXT NOT NULL,
    subject_id TEXT NOT NULL,
    source_ids TEXT NOT NULL,
    readers TEXT NOT NULL,
    payload TEXT NOT NULL,
    PRIMARY KEY (debate_id, memory_id),
    FOREIGN KEY (debate_id, round_id) REFERENCES debate_rounds ON DELETE CASCADE,
    FOREIGN KEY (debate_id, round_id, private_agent_id) REFERENCES debate_turns ON DELETE CASCADE,
    CHECK (
        (kind IN ('history','belief','peer_reading') AND private_agent_id IS NOT NULL
            AND private_agent_id = author_id
            AND ((kind = 'peer_reading' AND subject_id <> author_id)
                 OR (kind IN ('history','belief') AND subject_id = author_id)))
        OR (kind IN ('agreement','issue') AND private_agent_id IS NULL AND author_id = '@runtime')
        OR (kind = 'user_view' AND private_agent_id IS NULL AND author_id = 'user' AND subject_id = 'user')
    )
);

CREATE TABLE IF NOT EXISTS debate_embeddings (
    debate_id TEXT NOT NULL,
    memory_id TEXT NOT NULL,
    encoder TEXT NOT NULL,
    quote_hash BLOB NOT NULL,
    dimension INTEGER NOT NULL CHECK (dimension > 0),
    embedding BLOB NOT NULL CHECK (length(embedding) = dimension * 4),
    PRIMARY KEY (debate_id, memory_id, encoder),
    FOREIGN KEY (debate_id, memory_id) REFERENCES debate_memories ON DELETE CASCADE
);
COMMIT;
"""


@dataclass(frozen=True)
class StoredParticipant:
    profile: AgentProfile
    corpus_id: str

    def __post_init__(self):
        if not isinstance(self.profile, AgentProfile):
            raise ValueError("Expected a participant profile")
        if not isinstance(self.corpus_id, str) or not self.corpus_id.strip():
            raise ValueError("Expected a corpus ID")


@dataclass(frozen=True)
class StoredDebate:
    debate_id: str
    user_id: str
    name: str
    question: str
    topology: str
    config: dict
    status: str
    created_at: str
    participants: tuple[StoredParticipant, ...]

    def memory_access(self, next_round, published) -> MemoryAccess:
        """Apply the debate's original delivery rules to a committed prefix."""
        ids = tuple(p.profile.agent_id for p in self.participants)
        return MemoryAccess(self.user_id, self.debate_id, ids, self.topology, next_round, published,
                            explicit_targets=self.config.get("explicit_targets", False))


class DebateStore:
    """Bind catalog operations to one user. Opening a store never resumes a debate."""

    def __init__(self, path: Path, user_id: str):
        if not isinstance(user_id, str) or not user_id.strip():
            raise ValueError("Expected a user ID")
        self.user_id = user_id
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as db:
            db.executescript(SCHEMA)

    def _connect(self):
        db = sqlite3.connect(self.path)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        return db

    def create(self, name: str, question: str, topology: str,
               participants: tuple[StoredParticipant, ...], *, config: dict) -> StoredDebate:
        if not all(isinstance(v, str) and v.strip() for v in (name, question)):
            raise ValueError("Expected a debate name and question")
        if not isinstance(config, dict):
            raise ValueError("Expected a configuration object")
        participants = tuple(participants)
        if not all(isinstance(p, StoredParticipant) for p in participants):
            raise ValueError("Expected stored participants")
        debate_id = uuid4().hex
        self._validate_roster(debate_id, topology, participants)
        with closing(self._connect()) as db, db:
            cursor = db.execute("""
                INSERT INTO debates (debate_id, user_id, name, question, topology, config)
                VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT(user_id, name) DO NOTHING
            """, (debate_id, self.user_id, name, question, topology, json.dumps(config, allow_nan=False)))
            if not cursor.rowcount:
                raise ValueError("Debate name already exists for this user")
            db.executemany("""
                INSERT INTO debate_participants (debate_id, agent_id, position, profile, corpus_id)
                VALUES (?, ?, ?, ?, ?)
            """, ((debate_id, p.profile.agent_id, i, json.dumps(asdict(p.profile)), p.corpus_id)
                  for i, p in enumerate(participants)))
            return self._load(db, name)

    def _validate_roster(self, debate_id, topology, participants):
        ids = tuple(p.profile.agent_id for p in participants)
        MemoryAccess(self.user_id, debate_id, ids, topology, 1, ())
        if topology != "independent" and len(ids) != 2:
            raise ValueError("Exchange requires two participants")

    def list_debates(self) -> tuple[str, ...]:
        with closing(self._connect()) as db:
            rows = db.execute("SELECT name FROM debates WHERE user_id = ? ORDER BY name",
                              (self.user_id,))
            return tuple(row["name"] for row in rows)

    def load(self, name: str) -> StoredDebate:
        with closing(self._connect()) as db:
            db.execute("BEGIN")
            return self._load(db, name)

    def _load(self, db, name):
        row = db.execute("SELECT * FROM debates WHERE user_id = ? AND name = ?",
                         (self.user_id, name)).fetchone()
        if row is None:
            raise LookupError("Unknown debate for this user")
        roster = []
        for member in db.execute("""
            SELECT * FROM debate_participants WHERE debate_id = ? ORDER BY position
        """, (row["debate_id"],)):
            profile = AgentProfile(**json.loads(member["profile"]))
            if member["agent_id"] != profile.agent_id or member["position"] != len(roster):
                raise ValueError("Invalid stored participant identity or order")
            roster.append(StoredParticipant(profile, member["corpus_id"]))
        self._validate_roster(row["debate_id"], row["topology"], roster)
        fields = dict(row)
        fields["config"] = json.loads(fields["config"])
        if not isinstance(fields["config"], dict):
            raise ValueError("Invalid stored configuration")
        return StoredDebate(**fields, participants=tuple(roster))
