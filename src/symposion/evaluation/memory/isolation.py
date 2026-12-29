"""Check debate memory isolation offline with marked inputs and real SQLite checkpoints."""

import json
import re
import sqlite3
from collections import Counter
from contextlib import closing, redirect_stderr, redirect_stdout
from dataclasses import asdict, replace
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory

from symposion.knowledge.corpus import Corpus
from symposion.mas.config import PROFILES
from symposion.mas.memory.ownership import MemoryAccess, RecordKind
from symposion.mas.memory.ranking import select_memories
from symposion.mas.memory.retrieval import build_scope
from symposion.mas.persistence.checkpoint import RoundCheckpoint
from symposion.mas.persistence.storage import DebateStore, StoredParticipant
from symposion.mas.runner import corpus_path, execute_debate
from symposion.mas.runtime import Participant
from symposion.web.sessions import snapshot

from ..shared.reports import write_json
from .isolation_cases import ACTORS, QUESTION, calls, marker, public, visible_records


_MARKER = re.compile(r"@iso-[a-z0-9-]+@")


class Audit:
    """Keep the location and counts of violations without copying marked content."""

    def __init__(self, case, topology, phase):
        self.labels = dict(case=case, topology=topology, phase=phase)
        self.rows = []

    def check(self, surface, data, expected=(), *, n=None, actor=None, valid=True):
        seen = set(_MARKER.findall(json.dumps(data, default=str)))
        unexpected = seen.difference(expected)
        missing = set(expected) - seen
        self.rows.append(dict(
            **self.labels, surface=surface, round_id=n, actor=actor,
            expected=len(expected), unauthorized_hits=len(unexpected), missing_controls=len(missing),
            valid=valid, passed=valid and not unexpected and not missing))


class _LocalModel:
    """Exercise the normal model request path without credentials or network access."""

    model = "isolation-fixture"

    def __init__(self, audit, script):
        self.audit = audit
        self.script = iter(script)

    def complete(self, request):
        call = next(self.script, None)
        if call is None or call.tool not in {t["function"]["name"] for t in request["tools"]}:
            raise RuntimeError("Unexpected tool request during isolation evaluation")
        location = dict(n=call.round_id, actor=call.actor)
        self.audit.check("request." + call.tool, request, call.expected, **location)
        if call.recalled is not None:
            payload = json.loads(request["messages"][-1]["content"])
            self.audit.check("debate_memory", payload.get("debate_memory", []), call.recalled,
                             valid=payload["round_id"] == call.round_id, **location)
        fn = dict(name=call.tool, arguments=json.dumps(call.arguments))
        message = dict(tool_calls=[dict(type="function", function=fn)])
        return dict(choices=[dict(finish_reason="tool_calls", message=message)])


class _ObservedCheckpoint(RoundCheckpoint):
    """Collect only successful batches for offline replay of retrieval boundaries."""

    def __init__(self, store, name):
        super().__init__(store, name)
        self.rounds = []

    def restore(self, runtime):
        state = super().restore(runtime)
        self.rounds.extend(state[0])
        return state

    def commit(self, batch, *args, **kwargs):
        super().commit(batch, *args, **kwargs)
        self.rounds.append(batch)


def _decoys(records):
    """Vary one access condition at a time while retaining the same valid source IDs."""
    for record in records:
        if record.ownership.kind == RecordKind.PEER_READING:
            for label, changes in (("user", dict(user_id="foreign")),
                                   ("debate", dict(debate_id="foreign")),
                                   ("future", dict(round_id=3))):
                yield replace(record, ownership=replace(record.ownership, **changes),
                              text="Pain " + marker(label, 2, record.ownership.author_id, "reading"))


def _check_scopes(audit, case, checkpoint):
    """Replay each committed prefix with extra forbidden records before ranking."""
    debate = checkpoint.debate
    access = MemoryAccess(debate.user_id, debate.debate_id, ACTORS, debate.topology, 1, ())
    private = shared = ()
    for n, batch in enumerate(checkpoint.rounds, 1):
        if n > 1:
            pool = private + tuple(_decoys(private))
            for ctx, result in zip(batch.contexts, batch.results, strict=True):
                actor = ctx.agent_id
                visible = visible_records(case, debate.topology, n, actor)
                scope = build_scope(access, ctx, pool, shared, reading=result.reading)
                candidates = [asdict(record) for record in (*scope.private, *scope.shared)]
                audit.check("candidates", candidates, visible, n=n, actor=actor)
                ranked = select_memories(scope, top_k=None)
                audit.check("ranking", asdict(ranked), visible, n=n, actor=actor)

        for msg in batch.messages:
            if msg is not None:
                audit.check("publication", asdict(msg), public(case, n, msg.sender_id),
                            n=n, actor=msg.sender_id)
        messages = access.completed + tuple(m for m in batch.messages if m is not None)
        access = replace(access, next_round=n + 1, completed=messages)
        new_private, new_shared = batch.memory_updates(access, private)
        if new_private:
            for actor in (*ACTORS, "chair", "@runtime"):
                readable = [asdict(r) for r in new_private if access.can_read(actor, r.ownership)]
                expected = set()
                if actor in ACTORS:
                    expected.add(marker(case, n, actor, "reading" if n > 1 else "claim"))
                    if n == 2:
                        expected.update(marker(case, n, actor, f) for f in ("claim", "revision"))
                audit.check("private_access", readable, expected, n=n, actor=actor)
        private += new_private
        shared += new_shared


def _run(store, name, roster, case, *, resume=False, rollback=False):
    checkpoint = _ObservedCheckpoint(store, name)
    debate = checkpoint.debate
    topology = debate.topology
    audit = Audit(case, topology, "rollback" if rollback else "resume" if resume else "fresh")
    keys = {p.profile.agent_id: p.corpus.search("pain")[0].id for p in roster}
    model = _LocalModel(audit, calls(case, topology, keys, first=3 if resume else 1, rollback=rollback))
    events = []
    interrupted = False
    try:
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            execute_debate(QUESTION, roster, model, topology, debate.config, checkpoint=checkpoint,
                           resume=resume, on_event=events.append)
    except sqlite3.IntegrityError as exc:
        if not rollback or str(exc) != "isolation rollback":
            raise
        interrupted = True

    count = 3 if topology == "decentralized" and not rollback else 2
    complete = len(checkpoint.rounds) == count and next(model.script, None) is None
    audit.check("execution", [], valid=complete and interrupted == rollback)
    committed = [e.round_id for e in events if e.event == "round.committed"]
    first = 3 if resume else 1
    audit.check("events", [e.to_dict() for e in events], valid=(
        committed == list(range(first, count + 1))
        and events[-1].event == ("debate.failed" if rollback else "debate.completed")
        and all(e.round_id <= count for e in events if e.event == "message.published")))

    view = snapshot(store, debate.debate_id)
    expected = set().union(*(public(case, r, a) for r in range(1, count + 1) for a in ACTORS))
    audit.check("snapshot", view, expected, valid=(
        len(view["rounds"]) == count and view["status"] == ("running" if rollback else "completed")))
    for group in view["rounds"]:
        audit.check("metrics", group["metrics"], n=group["round_id"],
                    valid=len(group["metrics"]) >= len(ACTORS))
    _check_scopes(audit, case, checkpoint)
    return audit.rows


def _evaluate(path):
    roster = tuple(Participant(PROFILES[a], Corpus(corpus_path(a, False))) for a in ACTORS)
    participants = tuple(StoredParticipant(p.profile, p.profile.agent_id) for p in roster)
    alice, bob = (DebateStore(path, user) for user in ("alice", "bob"))
    rows = []

    def create(store, name, topology):
        exchange = topology == "decentralized"
        # Use the request path with the local fixture in place of the provider.
        config = dict(live=True, structured_arguments=True, matched_rounds=not exchange,
                      peer_understanding=exchange, dialogue_acts=exchange, belief_revision=exchange,
                      dynamic_termination=exchange, min_rounds=3 if exchange else None,
                      max_rounds=4 if exchange else None,
                      memory="recall", memory_top_k=4)
        return store.create(name, QUESTION, topology, participants, config=config)

    original = create(alice, "pain", "decentralized")
    with closing(sqlite3.connect(path)) as db:
        db.execute("""CREATE TRIGGER interrupt_round BEFORE INSERT ON debate_memories
                      WHEN NEW.round_id = 3 AND NEW.kind = 'issue'
                      BEGIN SELECT RAISE(ABORT, 'isolation rollback'); END""")
        rows.extend(_run(alice, "pain", roster, "original", rollback=True))
        db.execute("DROP TRIGGER interrupt_round")

    # Keep local graph IDs and the question identical, varying only the catalog identity.
    for store, name, case in ((bob, "pain", "otheruser"), (alice, "new", "otherdebate")):
        create(store, name, "decentralized")
        rows.extend(_run(store, name, roster, case))
    access = Audit("otheruser", "decentralized", "fresh")
    try:
        foreign = snapshot(bob, original.debate_id)
    except LookupError:
        access.check("foreign_snapshot_denied", [])
    else:
        access.check("foreign_snapshot_denied", foreign, valid=False)
    rows.extend(access.rows)
    rows.extend(_run(DebateStore(path, "alice"), "pain", roster, "original", resume=True))
    for topology in ("independent", "centralized", "hybrid"):
        create(alice, topology, topology)
        rows.extend(_run(alice, topology, roster, topology))
    return rows


def evaluate():
    with TemporaryDirectory() as tmp:
        rows = _evaluate(Path(tmp) / "debates.sqlite3")
    failed = [row for row in rows if not row["passed"]]
    return dict(checks=len(rows), passed=not failed, failed_checks=len(failed),
                unauthorized_hits=sum(r["unauthorized_hits"] for r in rows),
                missing_controls=sum(r["missing_controls"] for r in rows),
                by_topology=dict(Counter(r["topology"] for r in rows)),
                failures=failed), rows


def configure(parser):
    parser.add_argument("--output", type=Path, help="New directory for redacted JSON reports")
    parser.set_defaults(handler=main, parser=parser)


def main(args):
    try:
        report, rows = evaluate()
        if args.output:
            args.output.mkdir(parents=True, exist_ok=False)
            write_json(args.output / "summary.json", report)
            (args.output / "per_check.jsonl").write_text(
                "".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
        print(json.dumps(report, indent=2))
        if not report["passed"]:
            raise SystemExit(1)
    except (OSError, ValueError, RuntimeError, sqlite3.Error, LookupError) as exc:
        args.parser.error(str(exc))
