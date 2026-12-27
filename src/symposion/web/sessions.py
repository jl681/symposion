"""Owner-scoped read models and preparation for persistent debate workers."""

import json
import math
from contextlib import closing
from pathlib import Path

from symposion.agent.philosopher import validate_corpus
from symposion.knowledge.corpus import Corpus
from symposion.mas.belief_versions import BeliefVersion
from symposion.mas.checkpoint import RoundCheckpoint
from symposion.mas.context_budget import budget_from_config, memory_options
from symposion.mas.debate_sessions import validate_config
from symposion.mas.restoration import private_snapshot
from symposion.mas.runner import PROFILES, corpus_path, execute_debate
from symposion.mas.runtime import Participant
from symposion.mas.storage import StoredParticipant
from symposion.models.client import ModelClient


def summary(debate):
    # Show the configured policy, never its private limits or retrieved records.
    mode = debate.config.get("memory", "full")
    return dict(debate_id=debate.debate_id, name=debate.name, question=debate.question,
                topology=debate.topology, status=debate.status, created_at=debate.created_at,
                memory=mode if mode in ("full", "window", "recall") else None,
                agents=[p.profile.agent_id for p in debate.participants],
                live=debate.config.get("live"), provider=debate.config.get("provider"),
                model=debate.config.get("model"))


def _owned(store, db, debate_id):
    row = db.execute("SELECT name FROM debates WHERE user_id=? AND debate_id=?",
                     (store.user_id, debate_id)).fetchone()
    if row is None:
        raise LookupError("Unknown debate")
    return store._load(db, row["name"])


def lookup(store, debate_id):
    with closing(store._connect()) as db:
        db.execute("BEGIN")
        return _owned(store, db, debate_id)


def public_metrics(actor, metrics, *, failed=False):
    """Only project top-level counters. Speaker meters already include nested calls."""
    fields = ("llm_calls", "input_tokens", "output_tokens", "cache_hits", "cache_misses",
              "request_errors", "correction_count", "rejection_count", "turn_ms", "llm_ms")
    result = dict(actor=actor, failed=failed)
    for key in fields:
        value = metrics.get(key)
        valid = type(value) is int or (key.endswith("_ms") and type(value) is float and math.isfinite(value))
        result[key] = value if valid and value >= 0 else None
    return result


def snapshot(store, debate_id):
    """Read all committed answers in one transaction. Never return private turn envelopes."""
    with closing(store._connect()) as db:
        db.execute("BEGIN")
        debate = _owned(store, db, debate_id)
        rounds = {}
        for item in db.execute("""
            SELECT r.round_id, r.stage, r.orchestration_state, t.agent_id, t.payload
            FROM debate_rounds r JOIN debate_turns t USING (debate_id, round_id)
            JOIN debate_participants p USING (debate_id, agent_id)
            WHERE r.debate_id=? ORDER BY r.round_id, p.position
        """, (debate_id,)):
            n = item["round_id"]
            if n not in rounds:
                rounds[n] = dict(round_id=n, stage=item["stage"], answers=[], messages=[], metrics=[])
                coordination = json.loads(item["orchestration_state"])
                for key, actor in (("chair", "chair"), ("termination", "orchestrator")):
                    if envelope := coordination.get(key):
                        data = envelope["payload"]
                        if data.get("metrics") is not None:
                            rounds[n]["metrics"].append(public_metrics(
                                actor, data["metrics"], failed=bool(data.get("error"))))
            group = rounds[n]
            result = json.loads(item["payload"])["payload"]["result"]
            group["metrics"].append(public_metrics(item["agent_id"], result["metrics"]))
            answer = result["answer"]
            group["answers"].append(dict(agent_id=item["agent_id"], **{
                key: answer[key] for key in ("interpretation", "application", "clarification",
                                             "citations", "argument", "target_refs") if key in answer
            }))
        for item in db.execute("""
            SELECT committed_round, payload FROM debate_messages
            WHERE debate_id=? ORDER BY committed_round, message_id
        """, (debate_id,)):
            message = json.loads(item["payload"])["payload"]
            rounds[item["committed_round"]]["messages"].append({
                key: message[key] for key in ("id", "sender_id", "recipient_ids", "kind",
                                              "target_message_id", "target_refs", "act", "payload")
                if key in message
            })
        return dict(**summary(debate), rounds=list(rounds.values()),
                    tracks_beliefs=bool(debate.config.get("belief_revision")))


def prepare(store, request, saved=None):
    """Only server configuration and stored sessions can supply filesystem paths."""
    resume = saved is not None
    if resume:
        config = validate_config(saved.config)
        roster = saved.participants
    else:
        config = request.model_dump(exclude={"name", "question", "topology", "agents"})
        config.update(memory_options(budget_from_config(config)))
        roster = tuple(StoredParticipant(PROFILES[key], str(corpus_path(key, request.live)))
                       for key in request.agents)
    client = ModelClient.configure(config["provider"], config["model"], live=config["live"])
    participants = tuple(Participant(p.profile, Corpus(Path(p.corpus_id))) for p in roster)
    for p in participants:
        validate_corpus(p.profile, p.corpus)
    if not resume:
        config["model"] = client.model
        validate_config(config)
        saved = store.create(request.name, request.question, request.topology, roster, config=config)
    checkpoint = RoundCheckpoint(store, saved.name)

    def execute(observe):
        return execute_debate(saved.question, participants, client, saved.topology, config,
                              checkpoint=checkpoint, resume=resume, on_event=observe)

    return saved, execute


def inspect_turn(store, debate_id, round_id, agent_id, *, private=False):
    """Project one committed contribution. Never send a private envelope to a client."""
    with closing(store._connect()) as db:
        db.execute("BEGIN")
        debate = _owned(store, db, debate_id)
        row = db.execute("""
            SELECT t.payload, r.orchestration_state
            FROM debate_turns t JOIN debate_rounds r USING (debate_id, round_id)
            WHERE t.debate_id=? AND t.round_id=? AND t.agent_id=?
        """, (debate_id, round_id, agent_id)).fetchone()
    if row is None:
        raise LookupError("Unknown contribution")
    result = json.loads(row["payload"])["payload"]["result"]
    if result["agent_id"] != agent_id:
        raise LookupError("Unknown contribution")
    if private:
        fields = {
            "reading": ("message_id", "focus_ref", "thesis", "qualifications", "uncertainty"),
            "decision": ("act", "goal"),
            "revision": ("operation", "belief_id", "statement", "trigger_message", "trigger_ref"),
        }
        return {key: {field: result[key][field] for field in names if result[key].get(field)}
                for key, names in fields.items() if result.get(key)}

    # Resolve only cited IDs, against a server-selected corpus matching this checkpoint.
    fingerprint = json.loads(row["orchestration_state"]).get("corpora", {}).get(agent_id)
    passages = []
    if fingerprint and agent_id in PROFILES:
        try:
            corpus = Corpus(corpus_path(agent_id, debate.config["live"]))
            if corpus.fingerprint() == fingerprint:
                for key in result["answer"]["citations"]:
                    passage = corpus.read(key)
                    passages.append(dict(id=key, title=passage.title, chapter=passage.chapter,
                                         text=passage.text))
        except (OSError, ValueError, KeyError):
            passages = []
    return dict(tools=result["metrics"].get("actions", []), passages=passages)


def inspect_memory(store, debate_id, round_id, agent_id):
    """Project active commitments and interpretations without private reasoning."""
    with closing(store._connect()) as db:
        db.execute("BEGIN")
        debate = _owned(store, db, debate_id)
        snapshot = private_snapshot(db, debate, agent_id, round_id)
    records = []
    for record, reading in snapshot:
        owner = record.ownership
        source, = record.refs
        item = dict(kind=owner.kind.value, round_id=owner.round_id, subject_id=owner.subject_id,
                    source_message=source.message_id, source_ref=source.ref_id)
        if isinstance(record, BeliefVersion):
            item.update(role=record.belief.role.value, claim=record.belief.claim)
        elif reading is not None:
            # The formatted memory text also contains the reader's private rationale.
            item.update(thesis=reading.thesis, qualifications=reading.qualifications,
                        uncertainty=reading.uncertainty)
        else:
            raise ValueError("Unexpected private record")
        records.append(item)
    return dict(owner_id=agent_id, through_round=round_id, records=records)


def belief_history(store, debate_id, round_id, agent_id):
    """Return one speaker's opening commitments and explicit decisions up to a checkpoint."""
    with closing(store._connect()) as db:
        db.execute("BEGIN")
        _owned(store, db, debate_id)
        rows = db.execute("""
            SELECT t.round_id, t.payload
            FROM debate_turns t JOIN debate_rounds r USING (debate_id, round_id)
            WHERE t.debate_id=? AND t.agent_id=? AND t.round_id<=?
            ORDER BY t.round_id
        """, (debate_id, agent_id, round_id)).fetchall()
    if len(rows) != round_id:
        raise LookupError("Unknown contribution")

    timeline = []
    previous = {}
    for row in rows:
        turn = json.loads(row["payload"])["payload"]
        result = turn["result"]
        if result["agent_id"] != agent_id or turn["beliefs_after"] is None:
            raise LookupError("No belief tracking for this contribution")
        current = {b["id"]: b for b in turn["beliefs_after"]}
        revision = result["revision"]
        if row["round_id"] == 1:
            affected = current.values()
        elif revision and revision["operation"]:
            affected = [current[revision["belief_id"]]]
        else:
            affected = []
        for belief in affected:
            entry = {key: belief[key] for key in
                     ("id", "claim", "role", "active", "source_message", "source_ref")}
            entry.update(round_id=row["round_id"], operation="opening")
            if revision:
                entry.update(operation=revision["operation"], previous=previous[belief["id"]]["claim"],
                             trigger_message=revision["trigger_message"], trigger_ref=revision["trigger_ref"])
                # Retraction preserves the old claim as inactive. Its public withdrawal is separate.
                if not belief["active"]:
                    entry["withdrawal"] = revision["statement"]
            timeline.append(entry)
        previous = current
    return timeline
