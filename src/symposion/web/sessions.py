"""Owner-scoped read models and preparation for persistent debate workers."""

import json
import math
from contextlib import closing
from dataclasses import asdict
from pathlib import Path

from symposion.agent.philosopher import validate_corpus
from symposion.knowledge.corpus import Corpus
from symposion.mas.config import PROFILES, DebateConfig
from symposion.mas.memory.belief_versions import BeliefVersion
from symposion.mas.memory.context_budget import budget_from_config, memory_options
from symposion.mas.memory.retrieval_trace import RetrievalTrace
from symposion.mas.persistence.checkpoint import RoundCheckpoint
from symposion.mas.persistence.restoration import discussion_snapshot, private_history, private_snapshot, shared_snapshot
from symposion.mas.persistence.storage import StoredParticipant
from symposion.mas.runner import corpus_path, run_configured
from symposion.mas.runtime import Participant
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
        config = DebateConfig.from_saved(saved)
        roster = saved.participants
    else:
        config = request.debate_config
        roster = tuple(StoredParticipant(PROFILES[key], str(corpus_path(key, config.live)))
                       for key in config.agents)
    if not config.live:
        raise ValueError("Archived scripted sessions are read-only")
    client = ModelClient.configure(config.provider, config.model, live=True)
    participants = tuple(Participant(p.profile, Corpus(Path(p.corpus_id))) for p in roster)
    for p in participants:
        validate_corpus(p.profile, p.corpus)
    if not resume:
        saved = store.create(request.name, config.question, config.topology, roster,
                             config=config.options(client.model))
    checkpoint = RoundCheckpoint(store, saved.name)

    def execute(observe):
        return run_configured(config, participants, client, checkpoint=checkpoint,
                              resume=resume, on_event=observe)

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
            diagnostics = {}
            if debate.config.get("explicit_targets"):
                selection = private_history(db, debate, agent_id, round_id).target_selection
                if selection is not None:
                    diagnostics["target_selection"] = dict(target_message_id=selection.target_message_id,
                                                           reason=selection.reason)
            fields = {
                "reading": ("message_id", "focus_ref", "thesis", "qualifications", "uncertainty"),
                "decision": ("act", "goal"),
                "revision": ("operation", "belief_id", "statement", "trigger_message", "trigger_ref"),
            }
            for key, names in fields.items():
                if result.get(key):
                    diagnostics[key] = {field: result[key][field] for field in names if result[key].get(field)}
            return diagnostics

    # Resolve only cited IDs, against a server-selected corpus matching this checkpoint.
    fingerprint = json.loads(row["orchestration_state"]).get("corpora", {}).get(agent_id)
    passages = []
    if result["answer"]["citations"] and fingerprint and agent_id in PROFILES:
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


def inspect_questions(store, debate_id, round_id, reader):
    """Expose public question and response references within one reader's history."""
    with closing(store._connect()) as db:
        db.execute("BEGIN")
        debate = _owned(store, db, debate_id)
        state = discussion_snapshot(db, debate, reader, round_id)
    return dict(reader_id=reader, through_round=round_id,
                questions=[dict(asdict(t), status=t.status.value, resolution=t.resolution.value)
                           for t in state.questions],
                disagreements=[asdict(d) for d in state.disagreements])


def inspect_shared_memory(store, debate_id, round_id, reader):
    """Expose only public claims and their message-local origins for this reader."""
    with closing(store._connect()) as db:
        db.execute("BEGIN")
        debate = _owned(store, db, debate_id)
        records = shared_snapshot(db, debate, reader, round_id)
    return dict(reader_id=reader, through_round=round_id, records=[
        dict(kind=r.ownership.kind.value, round_id=r.ownership.round_id, text=r.text,
             sources=[dict(message_id=ref.message_id, ref_id=ref.ref_id) for ref in r.refs])
        for r in records
    ])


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


def inspect_retrieval(store, debate_id, round_id, agent_id):
    """Join recorded decisions to authorized pre-turn records without rerunning ranking."""
    with closing(store._connect()) as db:
        db.execute("BEGIN")
        debate = _owned(store, db, debate_id)
        row = db.execute("""
            SELECT t.payload FROM debate_turns t JOIN debate_rounds r USING (debate_id, round_id)
            WHERE t.debate_id=? AND t.round_id=? AND t.agent_id=?
        """, (debate_id, round_id, agent_id)).fetchone()
        if row is None or agent_id not in {p.profile.agent_id for p in debate.participants}:
            raise LookupError("Unknown contribution")
        turn = json.loads(row["payload"])["payload"]
        if turn["result"]["agent_id"] != agent_id or turn["question"] != debate.question:
            raise ValueError("Inconsistent retrieval turn")
        identity = dict(agent_id=agent_id, round_id=round_id)
        if turn.get("retrieval_trace") is None:
            return dict(**identity, status="missing")
        trace = RetrievalTrace.from_dict(turn["retrieval_trace"])
        if (trace.debate_id, trace.agent_id, trace.round_id) != (debate_id, agent_id, round_id):
            raise ValueError("Retrieval belongs to a different contribution")

        budget = budget_from_config(debate.config)
        options = memory_options(budget)
        used = sum(d.chars for d in trace.decisions if d.outcome == "included")
        history = sum(d.rank is not None and d.outcome == "included" for d in trace.decisions)
        expected = dict(**options, memory_chars=used) if budget else None
        if (turn["result"]["metrics"].get("context") != expected
                or budget and (used > budget.max_memory_chars or history > budget.top_k)):
            raise ValueError("Trace differs from the saved answer budget")

        ran = budget is not None and budget.needs_recall(round_id)
        visible = {}
        if ran:
            for record, reading in private_snapshot(db, debate, agent_id, round_id - 1):
                # Never render formatted peer notes. They contain a private rationale.
                visible[record.memory_id] = (record, reading.thesis if reading else record.text)
            for record in shared_snapshot(db, debate, agent_id, round_id - 1):
                visible[record.memory_id] = (record, record.text)
        if {d.memory_id for d in trace.decisions} != visible.keys():
            raise ValueError("Trace differs from the speaker's visible candidates")

    candidates = []
    for entry in trace.decisions:
        record, text = visible[entry.memory_id]
        candidates.append(dict(
            kind=record.ownership.kind.value, recorded_round=record.ownership.round_id, text=text,
            sources=[dict(message_id=r.message_id, ref_id=r.ref_id) for r in record.refs],
            outcome=entry.outcome, chars=entry.chars, rank=entry.rank, match=entry.match,
            focus_overlap=entry.focus_overlap, question_overlap=entry.question_overlap))
    return dict(**identity, status="recorded", scripted=trace.scripted, **options,
                recall_ran=ran, memory_chars=used, candidates=candidates)


def belief_history(store, debate_id, round_id, agent_id):
    """Expose verified versions and explicit decisions without private rationales."""
    with closing(store._connect()) as db:
        db.execute("BEGIN")
        debate = _owned(store, db, debate_id)
        events = private_history(db, debate, agent_id, round_id).evolution
    if events is None:
        raise LookupError("No belief tracking for this contribution")

    timeline = []
    for event in events:
        version = event.version
        belief = version.belief
        entry = dict(id=belief.id, role=belief.role.value, claim=belief.claim, active=belief.active,
                     source_message=belief.source_message, source_ref=belief.source_ref,
                     round_id=event.round_id, version=version.version, operation="opening")
        if revision := event.revision:
            previous = next(b for b in revision.before if b.id == belief.id)
            entry.update(operation=revision.operation.value, previous=previous.claim,
                         trigger_message=revision.trigger_message, trigger_ref=revision.trigger_ref)
            if not belief.active:
                entry["withdrawal"] = version.text
        timeline.append(entry)
    return timeline
