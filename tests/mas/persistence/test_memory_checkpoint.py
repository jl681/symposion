import json
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from symposion.mas.communication.context import AgentContext
from symposion.mas.memory.ownership import RecordKind
from symposion.mas.memory.ranking import select_memories
from symposion.mas.persistence.checkpoint import RoundCheckpoint
from symposion.mas.persistence.storage import DebateStore, StoredParticipant
from symposion.mas.runtime import OrchestrationRuntime
from symposion.web.sessions import belief_history, inspect_memory, inspect_shared_memory
from tests.fixtures.debates import choose, structured_turn, summary
from tests.fixtures.responses import response
from tests.fixtures.structured_exchange import StructuredExchangeTestCase


class MemoryCheckpointTests(StructuredExchangeTestCase):
    def setUp(self):
        super().setUp()
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "debates.db"
        self.routes = {"epictetus": "epicurus", "epicurus": "epictetus"}
        self.events = []

    def start(self, user="alice", *, resume=False, topology="decentralized"):
        store = DebateStore(self.path, user)
        if not resume:
            roster = tuple(StoredParticipant(p.profile, p.profile.agent_id) for p in self.roster)
            store.create("pain", "Pain?", topology, roster, config={})
        return OrchestrationRuntime("Pain?", self.roster, self.client, topology=topology,
                                    structured=True, checkpoint=RoundCheckpoint(store, "pain"),
                                    resume=resume, on_event=self.events.append)

    def opening(self, runtime, claim="Choice matters."):
        self.client.complete.side_effect = [
            call for key in self.keys for call in structured_turn(key, claim, endorsed=("t1",))]
        routes = self.routes if runtime.topology == "decentralized" else dict.fromkeys(runtime.ids, "chair")
        return runtime.run_round("opening", recipients=routes, beliefs={})

    def advance(self, runtime, first):
        calls = []
        for actor, key in zip(runtime.ids, self.keys):
            change = actor == "epictetus"
            calls.extend([
                summary(reason=f"Private reading by {actor}"),
                response("revise_belief", belief_id=f"1-{actor}/t1",
                         operation="narrow" if change else "retain",
                         statement="Only while lucid." if change else "", reason=f"Private reason by {actor}"),
                choose("agree"),
            ])
            calls.extend(structured_turn(key, "Only while lucid.", ("p1",), endorsed=("t1",)))
        self.client.complete.side_effect = calls
        return runtime.run_round("response", recipients=self.routes, beliefs=first.beliefs_after,
                                 peer_understanding=True, dialogue_acts=True, final=True)

    def rows(self, runtime):
        with closing(runtime.checkpoint.store._connect()) as db:
            return {r["memory_id"]: dict(r) for r in db.execute(
                "SELECT * FROM debate_memories WHERE debate_id = ?", (runtime.debate_id,))}

    def scope(self, runtime, actor="epictetus"):
        context = AgentContext(runtime.question, actor, runtime.next_round, "response",
                               runtime.memory_access.inbox(actor))
        return runtime.retrieval_scope(actor, context)

    def test_inspector_shows_only_the_current_claim_and_redacts_private_reasons(self):
        runtime = self.start()
        self.assertTrue(self.advance(runtime, self.opening(runtime)).complete)
        store = runtime.checkpoint.store
        for actor, expected, source in (("epictetus", "Only while lucid.", "2-epictetus"),
                                        ("epicurus", "Choice matters.", "1-epicurus")):
            view = inspect_memory(store, runtime.debate_id, 2, actor)
            self.assertNotIn("Private reading by", json.dumps(view))
            self.assertNotIn("Private reason by", json.dumps(view))
            self.assertCountEqual([r["kind"] for r in view["records"]], ["belief", "peer_reading"])
            belief, = [r for r in view["records"] if r["kind"] == "belief"]
            self.assertEqual((belief["claim"], belief["source_message"]), (expected, source))
        opening = inspect_memory(store, runtime.debate_id, 1, "epictetus")
        self.assertEqual([r["claim"] for r in opening["records"]], ["Choice matters."])

    def test_new_rows_only_preserve_private_versions_and_public_provenance(self):
        runtime = self.start()
        first = self.opening(runtime)
        original = self.rows(runtime)
        self.assertEqual(len(original), 5)
        self.assertTrue(self.advance(runtime, first).complete)
        rows = self.rows(runtime)
        self.assertEqual(len(rows), 11)
        self.assertEqual({k: rows[k] for k in original}, original)
        self.assertNotIn("belief/1-epicurus/t1/v2", rows)
        version = rows["belief/1-epictetus/t1/v2"]
        self.assertEqual(version["private_agent_id"], "epictetus")
        self.assertEqual(version["round_id"], 2)
        self.assertEqual(json.loads(version["source_ids"]), ["2-epictetus"])
        payload = json.loads(version["payload"])
        self.assertEqual(payload["previous_id"], "belief/1-epictetus/t1/v1")
        self.assertEqual(payload["operation"], "narrow")
        self.assertEqual(payload["trigger"], {"message_id": "1-epicurus", "ref_id": "p1"})
        self.assertEqual(payload["reason"], "Private reason by epictetus")
        reading = rows["peer_reading/2-epictetus"]
        self.assertEqual(reading["private_agent_id"], "epictetus")
        self.assertEqual(reading["subject_id"], "epicurus")
        self.assertEqual(json.loads(reading["source_ids"]), ["1-epicurus"])
        for row in rows.values():
            if row["kind"] in ("agreement", "issue"):
                self.assertIsNone(row["private_agent_id"])
                self.assertEqual(row["author_id"], "@runtime")
                self.assertNotIn("Private", row["payload"])
        agreement = rows["agreement/2-epictetus/t1"]
        self.assertEqual(json.loads(agreement["payload"])["refs"], [
            {"message_id": "2-epictetus", "ref_id": "t1"},
            {"message_id": "2-epicurus", "ref_id": "t1"}])
        self.assertEqual(self.client.complete.call_count, 18)
        self.client.complete.reset_mock()
        for _ in range(2):
            restored = self.start(resume=True)
            self.assertTrue(restored.finished)
            self.assertEqual(self.rows(restored), rows)
            for actor in runtime.ids:
                self.assertEqual(restored.belief_history_for(actor), runtime.belief_history_for(actor))
                self.assertEqual(restored.shared_memories_for(actor), runtime.shared_memories_for(actor))
                self.assertEqual(restored.private_memories_for(actor), runtime.private_memories_for(actor))
            self.assertNotIn("Private reading by epictetus", str(restored.private_memories_for("epicurus")))
        self.client.complete.assert_not_called()

    def test_late_memory_failure_rolls_back_every_table_before_retry(self):
        runtime = self.start()
        first = self.opening(runtime)
        before = self.rows(runtime)
        scope = self.scope(runtime)
        self.events.clear()
        with closing(runtime.checkpoint.store._connect()) as db:
            db.execute("""CREATE TRIGGER fail_agreement BEFORE INSERT ON debate_memories
                          WHEN NEW.round_id = 2 AND NEW.kind = 'agreement'
                          BEGIN SELECT RAISE(ABORT, 'memory interrupted'); END""")
        with self.assertRaisesRegex(sqlite3.IntegrityError, "memory interrupted"):
            self.advance(runtime, first)
        self.assertEqual(self.rows(runtime), before)
        self.assertEqual(runtime.completed, first.messages)
        self.assertEqual(runtime.next_round, 2)
        self.assertEqual(self.scope(runtime), scope)
        self.assertEqual(runtime.shared_memories_for("epictetus", round_id=2), ())
        self.assertEqual(len(runtime.belief_history_for("epictetus")), 1)
        self.assertEqual([len(agent.session.turns) for agent, _ in runtime.agents], [1, 1])
        self.assertNotIn("round.committed", [e.event for e in self.events])
        self.assertEqual(runtime.checkpoint.store.load("pain").status, "running")
        with closing(runtime.checkpoint.store._connect()) as db:
            for table, count in (("rounds", 1), ("turns", 2), ("messages", 2)):
                self.assertEqual(db.execute(f"SELECT COUNT(*) FROM debate_{table}").fetchone()[0], count)
            db.execute("DROP TRIGGER fail_agreement")
        resumed = self.start(resume=True)
        self.assertEqual(self.scope(resumed), scope)
        self.advance(resumed, resumed.restored[0])
        self.assertEqual(len(self.rows(self.start(resume=True))), 11)

    def test_silently_skipped_row_aborts_the_whole_round(self):
        runtime = self.start()
        with closing(runtime.checkpoint.store._connect()) as db:
            db.execute("""CREATE TRIGGER skip_issue BEFORE INSERT ON debate_memories
                          WHEN NEW.kind = 'issue' BEGIN SELECT RAISE(IGNORE); END""")
        with self.assertRaisesRegex(RuntimeError, "Incomplete debate memory write"):
            self.opening(runtime)
        self.assertEqual(self.rows(runtime), {})
        self.assertEqual(self.start(resume=True).next_round, 1)

    def test_replay_rejects_missing_extra_reassigned_or_altered_memory(self):
        runtime = self.start()
        self.opening(runtime)
        rows = self.rows(runtime)
        with closing(runtime.checkpoint.store._connect()) as db:
            for mutation in (
                "DELETE FROM debate_memories",
                "UPDATE debate_memories SET readers = '[\"user\"]' WHERE kind = 'agreement'",
                "UPDATE debate_memories SET source_ids = '[]' WHERE kind = 'issue'",
                """UPDATE debate_memories SET subject_id = 'epicurus', author_id = 'epicurus',
                   private_agent_id = 'epicurus' WHERE private_agent_id = 'epictetus'""",
                "UPDATE debate_memories SET payload = '{}' WHERE kind = 'belief'",
                """INSERT INTO debate_memories SELECT debate_id, 'extra', round_id, private_agent_id,
                   kind, author_id, subject_id, source_ids, readers, payload FROM debate_memories LIMIT 1""",
            ):
                with self.subTest(mutation=mutation), db:
                    db.execute(mutation)
                with self.assertRaisesRegex(ValueError, "Stored debate memories"):
                    self.start(resume=True)
                with db:
                    db.execute("DELETE FROM debate_memories")
                    db.executemany("INSERT INTO debate_memories VALUES (?,?,?,?,?,?,?,?,?,?)",
                                   [tuple(row.values()) for row in rows.values()])

    def test_legacy_round_is_rebuilt_without_backfill_before_new_commit(self):
        runtime = self.start()
        self.opening(runtime)
        scope = self.scope(runtime)
        self.assertEqual((scope.user_id, scope.debate_id, scope.agent_id, scope.round_id),
                         ("alice", runtime.checkpoint.debate.debate_id, "epictetus", 2))
        self.assertEqual((len(scope.private), len(scope.shared)), (1, 3))
        selected = select_memories(scope, top_k=1)
        self.assertEqual(selected.active_beliefs, scope.private)
        agreement, = selected.history
        self.assertEqual(agreement.record.ownership.kind, RecordKind.AGREEMENT)
        with closing(runtime.checkpoint.store._connect()) as db, db:
            state = json.loads(db.execute("SELECT orchestration_state FROM debate_rounds").fetchone()[0])
            state["version"] = 2
            db.execute("UPDATE debate_rounds SET orchestration_state = ?", (json.dumps(state),))
            db.execute("DELETE FROM debate_memories")
        resumed = self.start(resume=True)
        self.assertEqual(self.scope(resumed), scope)
        self.assertEqual(select_memories(self.scope(resumed), top_k=1), selected)
        self.assertEqual(self.rows(resumed), {})
        self.assertEqual(resumed.shared_memories_for("epictetus"), runtime.shared_memories_for("epictetus"))
        self.advance(resumed, resumed.restored[0])
        replayed = self.start(resume=True)
        self.assertEqual([v.version for v in replayed.belief_history_for("epictetus")], [1, 2])
        store = replayed.checkpoint.store
        history = belief_history(store, replayed.debate_id, 2, "epictetus")
        self.assertEqual([(e["round_id"], e["operation"], e["version"]) for e in history],
                         [(1, "opening", 1), (2, "narrow", 2)])
        self.assertEqual(belief_history(store, replayed.debate_id, 1, "epictetus"), history[:1])
        self.assertEqual((history[1]["previous"], history[1]["claim"]), ("Choice matters.", "Only while lucid."))
        self.assertEqual((history[1]["source_message"], history[1]["trigger_message"], history[1]["trigger_ref"]),
                         ("2-epictetus", "1-epicurus", "p1"))
        self.assertNotIn("Private", json.dumps(history))
        retained = belief_history(store, replayed.debate_id, 2, "epicurus")[-1]
        self.assertEqual((retained["operation"], retained["version"], retained["source_message"]),
                         ("retain", 1, "1-epicurus"))
        for n, claim in ((1, "Choice matters."), (2, "Only while lucid.")):
            view = inspect_memory(replayed.checkpoint.store, replayed.debate_id, n, "epictetus")
            self.assertEqual([r["claim"] for r in view["records"] if r["kind"] == "belief"], [claim])
            shared = inspect_shared_memory(replayed.checkpoint.store, replayed.debate_id, n, "epictetus")
            by_round = [r for r in shared["records"] if r["round_id"] == n and r["kind"] == "agreement"]
            self.assertEqual([r["text"] for r in by_round], [claim])
        self.assertEqual([r["round_id"] for r in self.rows(replayed).values()], [2] * 6)

    def test_same_name_and_local_ids_do_not_leak_across_users_or_chair_routes(self):
        for user in ("alice", "bob"):
            self.opening(self.start(user, topology="centralized"), f"Claim by {user}")
        for user in ("alice", "bob"):
            restored = self.start(user, resume=True, topology="centralized")
            shared = restored.shared_memories_for("chair")
            agreement, = [m for m in shared if m.ownership.kind is RecordKind.AGREEMENT]
            self.assertEqual(agreement.text, f"Claim by {user}")
            self.assertEqual(agreement.ownership.user_id, user)
            chair = inspect_shared_memory(restored.checkpoint.store, restored.debate_id, 1, "chair")
            self.assertEqual([r["text"] for r in chair["records"] if r["kind"] == "agreement"],
                             [f"Claim by {user}"])
            self.assertEqual(restored.private_memories_for("chair"), ())
            self.assertEqual(restored.private_memories_for("user"), ())
            for actor in restored.ids:
                issue, = restored.shared_memories_for(actor)
                view = inspect_shared_memory(restored.checkpoint.store, restored.debate_id, 1, actor)
                self.assertEqual([r["kind"] for r in view["records"]], ["issue"])
                self.assertEqual(issue.ownership.source_ids, (f"1-{actor}",))
                self.assertEqual(restored.private_memories_for(actor)[0].text, f"Claim by {user}")
                view = inspect_memory(restored.checkpoint.store, restored.debate_id, 1, actor)
                self.assertEqual([r["claim"] for r in view["records"]], [f"Claim by {user}"])
