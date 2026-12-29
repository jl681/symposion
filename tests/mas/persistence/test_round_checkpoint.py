import json
import sqlite3
import unittest
from contextlib import closing, redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from symposion.domain.profile import EPICTETUS_PROFILE, EPICURUS_PROFILE
from symposion.knowledge.corpus import Corpus
from tests.fixtures.model import complete, local_model
from symposion.mas.deliberation.termination import TerminationPolicy
from symposion.mas.persistence.checkpoint import RoundCheckpoint
from symposion.mas.persistence.storage import DebateStore, StoredParticipant
from symposion.mas.runtime import OrchestrationRuntime, Participant
from symposion.mas.topology.centralized import run_chaired
from symposion.mas.topology.decentralized import run_decentralized
from symposion.mas.topology.independent import run_independent, run_self_critique
from symposion.paths import PACKAGE


class CheckpointTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        output = redirect_stdout(StringIO())
        output.__enter__()
        self.addCleanup(output.__exit__, None, None, None)
        self.store = DebateStore(Path(tmp.name) / "debate.db", "alice")
        self.roster = tuple(Participant(p, Corpus(PACKAGE / "data" / p.agent_id))
                            for p in (EPICTETUS_PROFILE, EPICURUS_PROFILE))
        self.client = local_model()
        self.routes = {"epictetus": "epicurus", "epicurus": "epictetus"}

    def checkpoint(self, topology="decentralized"):
        participants = tuple(StoredParticipant(p.profile, p.profile.agent_id) for p in self.roster)
        self.store.create(topology, "Pain?", topology, participants, config={})
        return RoundCheckpoint(self.store, topology)

    def counts(self, checkpoint):
        with closing(self.store._connect()) as db:
            return tuple(db.execute(f"SELECT count(*) FROM debate_{table} WHERE debate_id = ?",
                                    (checkpoint.debate.debate_id,)).fetchone()[0]
                         for table in ("rounds", "turns", "messages"))

    def test_late_sql_failure_restores_last_round(self):
        observed = []
        checkpoint = self.checkpoint()
        runtime = OrchestrationRuntime("Pain?", self.roster, self.client,
                                       topology="decentralized", checkpoint=checkpoint,
                                       on_event=observed.append)
        self.assertEqual(runtime.memory_access.user_id, "alice")
        first = runtime.run_round("opening", recipients=self.routes)
        observed.clear()
        with closing(self.store._connect()) as db:
            db.execute("""CREATE TRIGGER fail_finish BEFORE UPDATE OF status ON debates
                          BEGIN SELECT RAISE(ABORT, 'interrupted'); END""")
        with self.assertRaisesRegex(sqlite3.IntegrityError, "interrupted"):
            runtime.run_round("objection", recipients=self.routes,
                              final=True)
        self.assertEqual(self.counts(checkpoint), (1, 2, 2))
        self.assertEqual(runtime.completed, first.messages)
        self.assertEqual(runtime.next_round, 2)
        self.assertEqual([len(a.session.turns) for a, _ in runtime.agents], [1, 1])
        self.assertEqual(self.store.load("decentralized").status, "running")
        names = [e.event for e in observed]
        self.assertEqual(names[-2:], ["round.failed", "debate.failed"])
        self.assertNotIn("round.committed", names)
        self.assertNotIn("message.published", names)

    def test_private_memories_survive_resume_and_exclude_failed_checkpoint(self):
        checkpoint = self.checkpoint()
        options = dict(topology="decentralized", structured=True, checkpoint=checkpoint)
        runtime = OrchestrationRuntime("Pain?", self.roster, self.client, **options)

        def advance(current, beliefs):
            return current.run_round(
                "opening" if current.next_round == 1 else "response",
                recipients=self.routes, peer_understanding=True, dialogue_acts=True, beliefs=beliefs)

        first = advance(runtime, {})
        second = advance(runtime, first.beliefs_after)
        committed = {actor: runtime.private_memories_for(actor) for actor in runtime.ids}
        for records in committed.values():
            self.assertEqual(len(records), 2)
            self.assertTrue(all(r.ownership.user_id == "alice" for r in records))
        with patch.object(checkpoint, "commit", side_effect=RuntimeError("write failed")):
            with self.assertRaisesRegex(RuntimeError, "write failed"):
                advance(runtime, second.beliefs_after)
        restored = OrchestrationRuntime("Pain?", self.roster, self.client, resume=True, **options)
        for actor in runtime.ids:
            self.assertEqual(runtime.private_memories_for(actor), committed[actor])
            self.assertEqual(restored.private_memories_for(actor), committed[actor])
        advance(restored, restored.restored[-1].beliefs_after)
        for actor in runtime.ids:
            memories = restored.private_memories_for(actor)
            self.assertEqual(sorted(r.ownership.round_id for r in memories), [1, 2, 3])
            self.assertEqual(len({r.memory_id for r in memories}), 3)
        self.assertTrue(self.client.complete.called)

    def test_overlapping_writers_cannot_both_commit(self):
        checkpoint = self.checkpoint()
        def runtime():
            return OrchestrationRuntime("Pain?", self.roster, self.client, topology="decentralized",
                                        checkpoint=RoundCheckpoint(self.store, "decentralized"))
        loser = runtime()
        winner = runtime()

        def during_generation(request):
            self.client.complete.side_effect = complete
            winner.run_round("opening", recipients=self.routes)
            return complete(request)

        self.client.complete.side_effect = during_generation
        with self.assertRaisesRegex(RuntimeError, "stale"):
            loser.run_round("opening", recipients=self.routes)
        self.assertEqual(self.counts(checkpoint), (1, 2, 2))
        self.assertEqual(loser.completed, ())
        self.assertTrue(all(not a.session.turns for a, _ in loser.agents))

    def test_failed_speaker_leaves_no_checkpoint(self):
        observed = []
        checkpoint = self.checkpoint()
        runtime = OrchestrationRuntime("Pain?", self.roster, self.client,
                                       topology="decentralized", checkpoint=checkpoint,
                                       on_event=observed.append)

        def fail_second(request):
            if self.client.complete.call_count > 3:
                raise OSError("offline")
            return complete(request)

        self.client.complete.side_effect = fail_second
        batch = runtime.run_round("opening", recipients=self.routes)
        self.assertFalse(batch.complete)
        self.assertIsNotNone(batch.results[0].answer)
        self.assertEqual(self.counts(checkpoint), (0, 0, 0))
        self.assertTrue(all(not agent.session.turns for agent, _ in runtime.agents))
        names = [e.event for e in observed]
        self.assertEqual(names[-2:], ["round.failed", "debate.failed"])
        self.assertNotIn("round.committed", names)
        self.assertNotIn("message.published", names)

    def test_independent_has_no_publications(self):
        checkpoint = self.checkpoint("independent")
        run_independent("Pain?", self.roster, self.client, checkpoint=checkpoint)
        self.assertEqual(self.counts(checkpoint), (1, 2, 0))
        self.assertEqual(self.store.load("independent").status, "completed")
        self.client.complete.reset_mock()
        with self.assertRaisesRegex(RuntimeError, "stale"):
            run_independent("Pain?", self.roster, self.client, checkpoint=checkpoint)
        self.client.complete.assert_not_called()

    def test_chair_tasks_commit_with_responses(self):
        for topology in ("centralized", "hybrid"):
            checkpoint = self.checkpoint(topology)
            run_chaired("Pain?", self.roster, self.client, topology=topology, checkpoint=checkpoint)
            self.client.complete.reset_mock()
            self.assertEqual(self.counts(checkpoint), (2, 4, 4))
            openings, restored, responses = run_chaired(
                "Pain?", self.roster, self.client, topology=topology, resume=True,
                checkpoint=RoundCheckpoint(self.store, topology))
            self.assertEqual(len(restored.messages), 2)
            self.assertEqual(len(openings), len(responses))
            self.client.complete.assert_not_called()
            with closing(self.store._connect()) as db:
                row = db.execute("""SELECT orchestration_state FROM debate_rounds
                                    WHERE debate_id = ? AND round_id = 2""",
                                 (checkpoint.debate.debate_id,)).fetchone()
                self.assertEqual(json.loads(row[0])["chair"]["kind"], "chair")

    def test_final_snapshot_includes_assessment_and_beliefs(self):
        checkpoint = self.checkpoint()
        events = run_decentralized("Pain?", self.roster, self.client, structured=True,
                                   peer_understanding=True,
                                   dialogue_acts=True, belief_revision=True, termination=TerminationPolicy(),
                                   checkpoint=checkpoint)
        self.assertEqual(self.counts(checkpoint), (len(events) // 2, len(events), len(events)))
        self.assertEqual(self.store.load("decentralized").status, "completed")
        with closing(self.store._connect()) as db:
            last = db.execute("SELECT orchestration_state FROM debate_rounds ORDER BY round_id DESC").fetchone()
            decision = json.loads(last[0])["termination"]["payload"]
            self.assertEqual(decision["stop_reason"], events[-1].termination.stop_reason)
            for row in db.execute("SELECT payload FROM debate_turns"):
                self.assertTrue(json.loads(row[0])["payload"]["beliefs_after"])


    def test_restart_at_third_round_restores_full_exchange(self):
        checkpoint = self.checkpoint()
        options = dict(structured=True, peer_understanding=True, dialogue_acts=True,
                       belief_revision=True, termination=TerminationPolicy())
        calls = []
        def interrupt(request):
            context = json.loads(request["messages"][-1]["content"])
            if context.get("round_id") and not context["searches"]:
                calls.append(context["round_id"])
                if calls == [1, 1, 2, 2, 3]:
                    raise KeyboardInterrupt("process stopped")
            return complete(request)

        self.client.complete.side_effect = interrupt
        with self.assertRaises(KeyboardInterrupt):
            run_decentralized("Pain?", self.roster, self.client, checkpoint=checkpoint, **options)
        self.assertEqual(self.counts(checkpoint), (2, 4, 4))
        reopened = DebateStore(self.store.path, "alice")
        calls.clear()
        with self.assertRaisesRegex(ValueError, "Exchange options"):
            run_decentralized("Pain?", self.roster, self.client, resume=True,
                              checkpoint=RoundCheckpoint(reopened, "decentralized"),
                              **dict(options, termination=TerminationPolicy(2, 8)))
        observed = []
        events = run_decentralized("Pain?", self.roster, self.client, resume=True,
                                   on_event=observed.append,
                                   checkpoint=RoundCheckpoint(reopened, "decentralized"),
                                   **options)
        self.assertEqual(observed[0].event, "debate.resumed")
        self.assertEqual(observed[0].round_id, 2)
        self.assertEqual([e.message_id for e in observed if e.event == "message.published"],
                         [item.message.id for item in events[4:]])
        self.assertEqual(len(calls), len(events) - 4)
        self.assertEqual(events[4].result.revision.before, events[2].beliefs_after)
        self.assertEqual(events[4].inbox_ids, ("1-epicurus", "2-epicurus"))
        self.assertEqual(events[-1].termination.stop_reason, "needs_user_input")
        restored = []
        self.client.complete.reset_mock()
        replay = run_decentralized("Pain?", self.roster, self.client, resume=True,
                                   on_event=restored.append,
                                   checkpoint=RoundCheckpoint(reopened, "decentralized"), **options)
        self.assertEqual(replay, events)
        self.assertEqual([e.event for e in restored], ["debate.resumed", "debate.completed"])
        self.assertEqual(observed[0].debate_id, restored[0].debate_id)
        self.assertNotEqual(observed[0].run_id, restored[0].run_id)
        self.client.complete.assert_not_called()

    def test_resume_independent_private_histories(self):
        cp = self.checkpoint("independent")
        runtime = OrchestrationRuntime("Pain?", self.roster, self.client, topology="independent",
                                       structured=True, checkpoint=cp)
        first = runtime.run_round("opening")
        self.client.complete.reset_mock()
        openings, replies = run_self_critique("Pain?", self.roster, self.client, checkpoint=cp, resume=True)
        contexts = [json.loads(call.args[0]["messages"][-1]["content"])
                    for call in self.client.complete.call_args_list]
        stages = [ctx["stage"] for ctx in contexts if not ctx["searches"]]
        self.assertEqual(openings, first.results)
        self.assertEqual(stages, ["self_critique", "self_critique"])
        self.assertEqual(len(replies), 2)

    def test_resume_chaired_openings_before_assignments(self):
        for topology in ("centralized", "hybrid"):
            cp = self.checkpoint(topology)
            runtime = OrchestrationRuntime("Pain?", self.roster, self.client, topology=topology,
                                           structured=True, checkpoint=cp)
            routes = {actor: ("chair", peer) if topology == "hybrid" else "chair"
                      for actor, peer in self.routes.items()}
            first = runtime.run_round("opening", recipients=routes)
            openings, plan, replies = run_chaired("Pain?", self.roster, self.client,
                                                   topology=topology, resume=True, checkpoint=cp)
            self.assertEqual(openings, first.results)
            self.assertEqual(len(plan.messages), 2)
            self.assertTrue(all(result.answer for result in replies))
            self.assertEqual(self.counts(cp), (2, 4, 4))

    def test_legacy_coordination_restores_without_fingerprints(self):
        cp = self.checkpoint("independent")
        expected = run_independent("Pain?", self.roster, self.client, checkpoint=cp)
        self.client.complete.reset_mock()
        with closing(self.store._connect()) as db, db:
            db.execute("UPDATE debate_rounds SET orchestration_state = ?",
                       (json.dumps(dict(version=1, chair=None, termination=None)),))
        self.assertEqual(run_independent("Pain?", self.roster, self.client, resume=True,
                                         checkpoint=cp), expected)
        self.client.complete.assert_not_called()

    def test_restore_rejects_drift_and_partial_history(self):
        cp = self.checkpoint("independent")
        run_independent("Pain?", self.roster, self.client, checkpoint=cp)
        self.client.complete.reset_mock()
        def restore():
            return run_independent("Pain?", self.roster, self.client, resume=True,
                                   checkpoint=RoundCheckpoint(self.store, "independent"))
        with patch.object(self.roster[0].corpus, "fingerprint", return_value="changed"):
            with self.assertRaisesRegex(ValueError, "Corpus"):
                restore()
        with closing(self.store._connect()) as db, db:
            db.execute("DELETE FROM debate_turns WHERE agent_id = 'epictetus'")
        with self.assertRaisesRegex(ValueError, "Incomplete private"):
            restore()
        self.client.complete.assert_not_called()
