"""Rebuild committed debate state from a single SQLite read snapshot."""

import json
from dataclasses import dataclass, field
from pathlib import Path

from symposion.agent.actions import StructuredAnswer
from symposion.mas.communication.context import AgentContext
from symposion.mas.communication.messages import AssignmentMessage, ChairResult, DebateMessage
from symposion.mas.deliberation.beliefs import Revision
from symposion.mas.deliberation.targets import TargetSelection
from symposion.mas.deliberation.termination import RoundDecision
from symposion.mas.deliberation.understanding import PeerReading
from symposion.mas.memory.belief_versions import BeliefVersion
from symposion.mas.memory.discussion import DiscussionState, discussion_state
from symposion.mas.memory.private import speaker_updates
from symposion.mas.memory.questions import QuestionThread
from symposion.mas.memory.records import MemoryRecord
from symposion.mas.memory.retrieval import current_private, visible_private, visible_shared
from symposion.mas.memory.shared import extract_shared_memories
from symposion.mas.persistence.memory_checkpoint import (
    memory_rows, verify_memories, verify_memory_rows,
)
from symposion.mas.persistence.serialization import PrivateTurn, loads
from symposion.mas.runtime import RoundResult, _publication


def _coordination_data(row):
    data = json.loads(row["orchestration_state"])
    if not isinstance(data, dict) or type(data.get("version")) is not int:
        raise ValueError("Invalid coordination state")
    if data["version"] not in (1, 2, 3):
        raise ValueError("Unknown coordination version")
    return data


def _coordination(row, runtime, published):
    data = _coordination_data(row)
    fields = {"version", "chair", "termination"}
    options = data.get("exchange_options")
    if options is not None and not isinstance(options, dict):
        raise ValueError("Invalid exchange options")
    # Earlier sessions, including topologies without exchange options, used full history.
    if (options or {}).get("context_budget") != (runtime.exchange_options or {}).get("context_budget"):
        raise ValueError("Context budget differs from checkpoint")
    if data["version"] in (2, 3):
        fields.update(("corpora", "exchange_options"))
        if options is not None and runtime.exchange_options is not None and options != runtime.exchange_options:
            raise ValueError("Exchange options differ from checkpoint")
        if data.get("corpora") != runtime.corpus_fingerprints:
            raise ValueError("Corpus contents changed since checkpoint")
    if set(data) != fields:
        raise ValueError("Invalid coordination fields")
    plan = None
    if data["chair"] is not None:
        plan = loads(json.dumps(data["chair"]), ChairResult, messages=published)
    if data["termination"] is not None:
        if runtime.topology != "decentralized":
            raise ValueError("Unexpected termination decision")
    return plan, data["termination"], data["version"]


def _publishes(topology, n):
    return topology == "decentralized" or (topology != "independent" and n == 1)


def _messages(db, debate, n, ids, plan):
    speakers = {}
    assignments = {}
    for row in db.execute("SELECT * FROM debate_messages WHERE debate_id = ? AND committed_round = ?",
                          (debate.debate_id, n)):
        chair = row["sender_id"] == "chair"
        message = loads(row["payload"], AssignmentMessage if chair else DebateMessage)
        if message.id != row["message_id"] or message.sender_id != row["sender_id"]:
            raise ValueError("Inconsistent stored message identity")
        if chair:
            assignments[message.id] = message
        else:
            if message.round_id != n or message.sender_id in speakers:
                raise ValueError("Invalid publication round or duplicate speaker")
            if message.argument and message.argument.dialogue_only and not debate.config.get("act_responses"):
                raise ValueError("Unexpected dialogue reply under the recorded response evidence policy")
            speakers[message.sender_id] = message
    if assignments != ({m.id: m for m in plan.messages} if plan else {}):
        raise ValueError("Assignments differ from the chair plan")
    if set(speakers) != (set(ids) if _publishes(debate.topology, n) else set()):
        raise ValueError("Incomplete round publications")
    return tuple(speakers.get(actor) for actor in ids)


def _public_rounds(db, debate, reader: str, through: int):
    """Load complete speaker publications up to the requested committed boundary."""
    ids = tuple(p.profile.agent_id for p in debate.participants)
    chair = reader == "chair" and debate.topology in ("centralized", "hybrid")
    if through < 1 or (reader not in ids and not chair):
        raise LookupError("Unknown memory reader")
    rounds = db.execute("""
        SELECT round_id, orchestration_state FROM debate_rounds
        WHERE debate_id=? AND round_id<=? ORDER BY round_id
    """, (debate.debate_id, through)).fetchall()
    if len(rounds) != through:
        raise LookupError("Unknown committed round")

    publications = []
    for row in rounds:
        n = row["round_id"]
        # Chair assignments and unpublished answers cannot contribute shared evidence.
        messages = _messages(db, debate, n, ids, None) if _publishes(debate.topology, n) else ()
        publications.append((row, messages))
    return publications


def discussion_snapshot(db, debate, reader: str, through: int) -> DiscussionState:
    """Reconstruct links from the public log without loading private turns or memory rows."""
    rounds = _public_rounds(db, debate, reader, through)
    published = tuple(message for _, messages in rounds for message in messages)
    access = debate.memory_access(through + 1, published)
    return discussion_state(access, reader)


def question_snapshot(db, debate, reader: str, through: int) -> tuple[QuestionThread, ...]:
    return discussion_snapshot(db, debate, reader, through).questions


def shared_snapshot(db, debate, reader: str, through: int) -> tuple[MemoryRecord, ...]:
    """Rebuild debate-owned records from publications, without reading any private turns."""
    rounds = _public_rounds(db, debate, reader, through)
    published = ()
    records, expected = [], []
    for row, messages in rounds:
        n = row["round_id"]
        published += messages
        access = debate.memory_access(n + 1, published)
        updates = extract_shared_memories(access)
        records.extend(updates)
        if _coordination_data(row)["version"] == 3:
            expected.extend(memory_rows(access, updates))

    stored = db.execute("""
        SELECT * FROM debate_memories WHERE debate_id=? AND kind IN ('agreement', 'issue') AND round_id<=?
        ORDER BY memory_id
    """, (debate.debate_id, through))
    verify_memory_rows(stored, expected)
    return visible_shared(access, reader, tuple(records))


@dataclass(frozen=True)
class BeliefEvent:
    round_id: int
    version: BeliefVersion
    revision: Revision | None


@dataclass(frozen=True)
class PrivateHistory:
    current: tuple[tuple[MemoryRecord, PeerReading | None], ...]
    evolution: tuple[BeliefEvent, ...] | None
    target_selection: TargetSelection | None = field(repr=False)


def _check_selection(state, access):
    """Recheck eligibility in the original inbox, before this round was delivered."""
    if state.target_selection is not None:
        if not access.explicit_targets:
            raise ValueError("Unexpected private target selection")
        state.target_selection.resolve(access, state.result.agent_id)


def private_snapshot(db, debate, actor: str, through: int) -> tuple[tuple[MemoryRecord, PeerReading | None], ...]:
    """Expose only active records to the snapshot and retrieval views."""
    return private_history(db, debate, actor, through).current


def private_history(db, debate, actor: str, through: int) -> PrivateHistory:
    """Replay only this speaker's committed prefix, without a live runtime or local corpus."""
    ids = tuple(p.profile.agent_id for p in debate.participants)
    turns = db.execute("""
        SELECT t.round_id, t.payload, r.orchestration_state
        FROM debate_turns t JOIN debate_rounds r USING (debate_id, round_id)
        WHERE t.debate_id=? AND t.agent_id=? AND t.round_id<=? ORDER BY t.round_id
    """, (debate.debate_id, actor, through)).fetchall()
    if through < 1 or actor not in ids or len(turns) != through:
        raise LookupError("Unknown contribution")
    position = ids.index(actor)
    published = ()
    previous = None
    selection = None
    latest = {}
    events = []
    records, readings, expected = [], {}, []
    for row in turns:
        n = row["round_id"]
        # A private reading or belief always has a corresponding speaker publication.
        if not _publishes(debate.topology, n):
            continue
        messages = _messages(db, debate, n, ids, None)
        state = loads(row["payload"], PrivateTurn, messages=published + messages, previous_beliefs=previous)
        if state.result.agent_id != actor or state.question != debate.question:
            raise ValueError("Inconsistent private turn")
        _check_selection(state, debate.memory_access(n, published))
        if n == through:
            selection = state.target_selection
        published += messages
        access = debate.memory_access(n + 1, published)
        previous = state.beliefs_after
        updates = speaker_updates(access, state.result, messages[position], previous, latest)
        records.extend(updates)
        for record in updates:
            if isinstance(record, BeliefVersion):
                latest[record.belief.id] = record
                if n == 1:
                    events.append(BeliefEvent(n, record, None))
            else:
                readings[record.memory_id] = state.result.reading
        # An explicit retain has a new peer trigger but reuses the existing version.
        revision = state.result.revision
        if revision and revision.operation is not None:
            events.append(BeliefEvent(n, latest[revision.belief_id], revision))
        if _coordination_data(row)["version"] == 3:
            expected.extend(memory_rows(access, updates))

    stored = db.execute("""
        SELECT * FROM debate_memories WHERE debate_id=? AND private_agent_id=? AND round_id<=?
        ORDER BY memory_id
    """, (debate.debate_id, actor, through))
    verify_memory_rows(stored, expected)
    visible = visible_private(access, actor, tuple(records)) if records else ()
    if len(visible) != len(records):
        raise PermissionError("Unexpected private memory owner")
    current = tuple((r, readings.get(r.memory_id)) for r in current_private(visible))
    return PrivateHistory(current, tuple(events) if previous is not None else None, selection)


def restore_rounds(db, debate, runtime):
    """Validate the full prefix before installing histories on the new runtime."""
    for (agent, _), participant in zip(runtime.agents, debate.participants, strict=True):
        identifier = Path(participant.corpus_id)
        directory = agent.corpus.directory
        if directory.parts[-len(identifier.parts):] != identifier.parts:
            raise ValueError("Corpus ID differs from checkpoint")
    ids = runtime.ids
    published = ()
    rounds = []
    histories = {actor: [] for actor in ids}
    beliefs = {}
    memories = ()
    shared = ()
    expected_memories = []
    plan = decision = None
    chaired = debate.topology in ("centralized", "hybrid")
    rows = db.execute("SELECT * FROM debate_rounds WHERE debate_id = ? ORDER BY round_id",
                      (debate.debate_id,))
    for n, row in enumerate(rows, 1):
        if row["round_id"] != n or (decision and decision.stop_reason):
            raise ValueError("Expected contiguous rounds through the stop decision")
        stage = row["stage"]
        if (n == 1 and stage != "opening") or (n > 1 and debate.topology != "decentralized"
                and (n != 2 or stage != ("response" if chaired else "self_critique"))):
            raise ValueError("Invalid checkpoint stage")
        plan, raw_decision, version = _coordination(row, runtime, published)
        if bool(plan) != (chaired and n == 2):
            raise ValueError("Missing or unexpected chair plan")
        messages = _messages(db, debate, n, ids, plan)
        access = debate.memory_access(n, published)
        contexts = tuple(
            AgentContext(debate.question, actor, n, stage, access.inbox(actor, plan.messages if plan else ()),
                         question_peer_id=runtime.question_peers.get(actor),
                         act_responses=runtime.act_responses and stage == "response",
                         target_message_id=message.target_message_id if runtime.explicit_targets else None)
            for actor, message in zip(ids, messages, strict=True))
        public = tuple(m for m in messages if m is not None)
        published += public
        decision = (loads(json.dumps(raw_decision), RoundDecision, messages=published)
                    if raw_decision is not None else None)
        snapshot = debate.memory_access(n + 1, published)
        payloads = {r["agent_id"]: r["payload"] for r in db.execute(
            "SELECT agent_id, payload FROM debate_turns WHERE debate_id = ? AND round_id = ?",
            (debate.debate_id, n))}
        if set(payloads) != set(ids):
            raise ValueError("Incomplete private histories")
        results = []
        selections = {}
        for (agent, _), context, message in zip(runtime.agents, contexts, messages, strict=True):
            actor = context.agent_id
            state = loads(payloads[actor], PrivateTurn, messages=published if public else (),
                          previous_beliefs=beliefs.get(actor))
            result = state.result
            if (state.question != debate.question or result.agent_id != actor
                    or result.metrics.get("stage") != stage
                    or isinstance(result.answer, StructuredAnswer) != runtime.structured):
                raise ValueError("Private turn differs from debate configuration")
            _check_selection(state, access)
            if state.target_selection is not None:
                selections[actor] = state.target_selection
            if message and _publication(context, result, message.recipient_ids, runtime.structured) != message:
                raise ValueError("Publication differs from private history")
            if context.assignment:
                expected = (context.assignment.payload.source_node,) if context.peers else ()
                if result.answer.target_refs != expected:
                    raise ValueError("Response differs from assigned focus")
            if n == 1 and actor in runtime.fixed and state.turn != runtime.fixed[actor]:
                raise ValueError("Fixed opening differs from checkpoint")
            for key in result.answer.citations:
                try:
                    agent.corpus.read(key)
                except KeyError as exc:
                    raise ValueError("Missing checkpoint citation") from exc
            if state.beliefs_after is not None:
                beliefs[actor] = state.beliefs_after
            histories[actor].append(state.turn)
            results.append(result)
        if beliefs and set(beliefs) != set(ids):
            raise ValueError("Incomplete belief snapshots")
        batch = RoundResult(contexts, tuple(results), messages, beliefs.copy() or None, decision,
                            target_selections=selections)
        private, public_records = batch.memory_updates(snapshot, memories)
        # Versions 1 and 2 saved the evidence only. Replay never rewrites old rounds.
        if version == 3:
            expected_memories.extend(memory_rows(snapshot, private + public_records))
        memories += private
        shared += public_records
        rounds.append(batch)

    verify_memories(db, debate.debate_id, expected_memories)
    finished = debate.status == "completed"
    if ((finished and not rounds) or (chaired and finished != (len(rounds) == 2))
            or (decision and bool(decision.stop_reason) != finished)):
        raise ValueError("Checkpoint status differs from round history")
    for agent, _ in runtime.agents:
        agent.session.turns.extend(histories[agent.profile.agent_id])
    runtime.completed = published
    runtime._private_memories = memories
    runtime._shared_memories = shared
    runtime.next_round = len(rounds) + 1
    return tuple(rounds), plan, finished
