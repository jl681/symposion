"""Lazy per-memory SQLite cache for exact cosine retrieval."""

import hashlib
import sqlite3
import struct

from symposion.agent.actions import RecallMemory
from symposion.agent.semantic_retrieval import Encoder, Vector, matches_intent, unit_vector
from symposion.agent.storage import EMBEDDING_SCHEMA, read_memory_rows


class CachedEncoder:
    """Bind one session snapshot to a specific model revision and preprocessing."""

    def __init__(self, db: sqlite3.Connection, session: str, key: str, encode: Encoder,
                 *, through_turn: int | None = None, intent: RecallMemory | None = None):
        if db.in_transaction or not key.strip():
            raise ValueError("Expected an idle connection and a versioned encoder key")
        db.execute("PRAGMA foreign_keys = ON")
        db.execute(EMBEDDING_SCHEMA)
        self.db = db
        self.session = session
        self.key = key
        self.encode = encode
        self.rows = read_memory_rows(db, session, through_turn=through_turn)
        if intent is not None:
            self.rows = [(mid, m) for mid, m in self.rows if matches_intent(m, intent)]
        self.hits = 0

    @property
    def memories(self):
        return [memory for _, memory in self.rows]

    def __call__(self, question: str, quotes: list[str]) -> list[Vector]:
        if quotes != [memory.quote for _, memory in self.rows]:
            raise ValueError("Quotes do not match the session snapshot")
        rows = self.db.execute("""
            SELECT e.memory_id, e.quote_hash, e.dimension, e.embedding
            FROM memory_embeddings e JOIN memories m ON m.id = e.memory_id
            JOIN turns t ON t.id = m.turn_id
            WHERE t.session = ? AND e.encoder = ?
        """, (self.session, self.key)).fetchall()
        cached = {mid: (digest, size, blob) for mid, digest, size, blob in rows}
        vectors = {}
        missing = []
        for mid, memory in self.rows:
            digest = hashlib.sha256(memory.quote.encode()).digest()
            if mid in cached and cached[mid][0] == digest:
                _, size, blob = cached[mid]
                vectors[mid] = struct.unpack(f"<{size}f", blob)
            else:
                missing.append((mid, memory, digest))

        # No SQLite write lock while the model runs. The query is never cached.
        batch = self.encode(question, [m.quote for _, m, _ in missing])
        if len(batch) != len(missing) + 1:
            raise ValueError("Unexpected embedding count")
        query = unit_vector(batch[0])
        size = len(query)
        for vector in vectors.values():
            if len(vector) != size:
                raise ValueError("Cached dimension differs from query. Check encoder version.")
            unit_vector(vector)
        self.hits = len(vectors)
        writes = []
        for (mid, memory, digest), vector in zip(missing, batch[1:], strict=True):
            normalized = unit_vector(vector)
            if len(normalized) != size:
                raise ValueError("Embedding dimension differs from query")
            blob = struct.pack(f"<{size}f", *normalized)
            vectors[mid] = struct.unpack(f"<{size}f", blob)
            writes.append((mid, self.key, digest, size, blob, mid, memory.turn_id, memory.quote, self.session))

        if writes:
            with self.db:
                cursor = self.db.executemany("""
                    INSERT INTO memory_embeddings (memory_id, encoder, quote_hash, dimension, embedding)
                    SELECT ?, ?, ?, ?, ? FROM memories m JOIN turns t ON t.id = m.turn_id
                    WHERE m.id = ? AND m.turn_id = ? AND m.quote = ? AND t.session = ?
                    ON CONFLICT(memory_id, encoder) DO UPDATE SET
                        quote_hash=excluded.quote_hash, dimension=excluded.dimension,
                        embedding=excluded.embedding
                """, writes)
                if cursor.rowcount != len(writes):
                    raise RuntimeError("Source memories changed during encoding. Retry retrieval.")
        return [query, *(vectors[mid] for mid, _ in self.rows)]
