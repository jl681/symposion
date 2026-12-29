"""Canonical SQLite rows for the memories derived from a committed debate round."""

import json
from dataclasses import asdict

from symposion.mas.memory.ownership import MemoryAccess, Scope
from symposion.mas.memory.records import MemoryRecord


def memory_rows(access: MemoryAccess, records: tuple[MemoryRecord, ...]) -> list[dict]:
    """Keep ownership in queryable columns and claim-specific details in the payload."""
    rows = []
    for record in records:
        owner = record.ownership
        if owner.round_id != access.next_round - 1:
            raise ValueError("Memory belongs to a different checkpoint round")
        record.check_write(access, owner.author_id)
        payload = asdict(record)
        del payload["ownership"], payload["memory_id"]
        payload["schema_version"] = 1
        rows.append(dict(
            debate_id=owner.debate_id, memory_id=record.memory_id, round_id=owner.round_id,
            private_agent_id=owner.owner_id if owner.scope is Scope.PRIVATE else None,
            kind=owner.kind.value, author_id=owner.author_id, subject_id=owner.subject_id,
            source_ids=json.dumps(owner.source_ids), readers=json.dumps(owner.readers),
            payload=json.dumps(payload, ensure_ascii=False, allow_nan=False, sort_keys=True),
        ))
    return rows


def insert_memories(db, rows):
    """Use the caller's transaction, after inserting the referenced private turns."""
    if not rows:
        return
    cursor = db.executemany("""
        INSERT INTO debate_memories
            (debate_id, memory_id, round_id, private_agent_id, kind, author_id, subject_id,
             source_ids, readers, payload)
        VALUES (:debate_id, :memory_id, :round_id, :private_agent_id, :kind, :author_id,
                :subject_id, :source_ids, :readers, :payload)
    """, rows)
    if cursor.rowcount != len(rows):
        raise RuntimeError("Incomplete debate memory write")


def verify_memory_rows(rows, expected: list[dict]) -> None:
    """Compare rows in memory ID order with the projection for the same scope."""
    if [dict(row) for row in rows] != sorted(expected, key=lambda row: row["memory_id"]):
        raise ValueError("Stored debate memories differ from committed history")


def verify_memories(db, debate_id: str, expected: list[dict]) -> None:
    """Check the entire projection before exposing any restored history to a reader."""
    rows = db.execute("""
        SELECT * FROM debate_memories WHERE debate_id = ? ORDER BY memory_id
    """, (debate_id,))
    verify_memory_rows(rows, expected)
