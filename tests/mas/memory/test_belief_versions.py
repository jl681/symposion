import json
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from symposion.mas.communication.context import AgentContext
from symposion.mas.deliberation.beliefs import Operation
from symposion.mas.memory.ownership import RecordKind
from symposion.mas.memory.private import extract_private_memories
from symposion.mas.memory.ranking import select_memories
from symposion.mas.memory.records import ArgumentRef
from symposion.mas.persistence.checkpoint import RoundCheckpoint
from symposion.mas.persistence.storage import DebateStore, StoredParticipant
from symposion.mas.runtime import OrchestrationRuntime
from tests.fixtures.debates import choose, structured_turn, summary
from tests.fixtures.responses import response
from tests.fixtures.structured_exchange import StructuredExchangeTestCase


class BeliefVersionTests(StructuredExchangeTestCase):
    def setUp(self):
        super().setUp()
        self.routes = {"epictetus": "epicurus", "epicurus": "epictetus"}
        self.events = []
        self.runtime = self.start()

    def start(self, **options):
        return OrchestrationRuntime("Pain?", self.roster, self.client, structured=True,
                                    topology="decentralized", on_event=self.events.append, **options)

    def retrieval_scope(self):
        context = AgentContext(self.runtime.question, "epictetus", self.runtime.next_round, "response",
                               self.runtime.memory_access.inbox("epictetus"))
        return self.runtime.retrieval_scope("epictetus", context)

    def opening(self, *, assumption=False):
        calls = structured_turn(self.keys[0], "Always")
        if assumption:
            fn = calls[-1]["choices"][0]["message"]["tool_calls"][0]["function"]
            args = json.loads(fn["arguments"])
            graph = args["argument"]
            graph["nodes"].append(dict(id="a1", role="assumption", basis="interpretation",
                                       text="Choice is possible", citations=[]))
            graph["inferences"][0]["premises"].append("a1")
            fn["arguments"] = json.dumps(args)
        self.client.complete.side_effect = calls + structured_turn(self.keys[1], "Never")
        return self.runtime.run_round("opening", recipients=self.routes, beliefs={})

    def advance(self, prior, operation, statement="", *, ref="t1", focus="p1"):
        calls = []
        for actor, key in zip(self.runtime.ids, self.keys):
            op, text, node = (operation, statement, ref) if actor == "epictetus" else ("retain", "", "t1")
            calls.append(summary(focus))
            if any(b.active for b in prior[actor]):
                calls.append(response("revise_belief", belief_id=f"1-{actor}/{node}", operation=op,
                                      statement=text, reason=f"Private reason for {actor}"))
            calls.append(choose("distinguish"))
            calls.extend(structured_turn(key, text or "Different public wording", (focus,)))
        self.client.complete.side_effect = calls
        batch = self.runtime.run_round("response", recipients=self.routes, beliefs=prior,
                                       peer_understanding=True, dialogue_acts=True)
        self.assertTrue(batch.complete, [r.error for r in batch.results])
        return batch

    def test_retain_skips_a_version_and_changes_link_to_their_actual_trigger(self):
        first = self.opening()
        second = self.advance(first.beliefs_after, "narrow", "Only if lucid", focus="i1")
        third = self.advance(second.beliefs_after, "retain")
        fourth = self.advance(third.beliefs_after, "clarify", "Lucid means able to choose")
        self.advance(fourth.beliefs_after, "replace", "Judgment alone does not suffice")
        history = self.runtime.belief_history_for("epictetus", "1-epictetus/t1")
        self.assertEqual([v.version for v in history], [1, 2, 3, 4])
        self.assertEqual([v.ownership.round_id for v in history], [1, 2, 4, 5])
        self.assertEqual([v.operation for v in history],
                         [None, Operation.NARROW, Operation.CLARIFY, Operation.REPLACE])
        self.assertEqual([v.previous_id for v in history], [None] + [v.memory_id for v in history[:-1]])
        self.assertEqual(len({v.memory_id for v in history}), 4)
        self.assertEqual({v.belief.id for v in history}, {"1-epictetus/t1"})
        self.assertEqual([v.trigger for v in history], [
            None, ArgumentRef("1-epicurus", "i1"), ArgumentRef("3-epicurus", "p1"),
            ArgumentRef("4-epicurus", "p1")])
        self.assertEqual(history[1].refs, (ArgumentRef("2-epictetus", "t1"),))
        self.assertEqual(history[1].reason, "Private reason for epictetus")
        self.assertEqual(history[0].text, "Always")
        records = self.runtime.private_memories_for("epictetus")
        self.assertEqual(self.retrieval_scope().private, records)
        self.assertEqual([r for r in records if r.ownership.kind is RecordKind.BELIEF], [history[-1]])
        self.assertEqual(select_memories(self.retrieval_scope()).active_beliefs, (history[-1],))
        self.assertEqual(len(records), 5)
        self.assertEqual(len(self.runtime.belief_history_for("epicurus")), 1)
        for other in ("epicurus", "chair", "user", "@runtime"):
            self.assertEqual(self.runtime.belief_history_for(other, "1-epictetus/t1"), ())
        self.assertNotIn("Private reason", str(self.events))
        self.assertNotIn("Private reason", str(second.messages))
        self.assertEqual(self.client.complete.call_count, 6 + 4 * 12)

    def test_withdrawal_preserves_the_last_claim_and_stays_inactive(self):
        first = self.opening()
        second = self.advance(first.beliefs_after, "narrow", "Only if lucid")
        third = self.advance(second.beliefs_after, "retract", "I withdraw that condition")
        self.advance(third.beliefs_after, "retain")
        opening, narrowed, withdrawn = self.runtime.belief_history_for("epictetus")
        self.assertEqual(opening.text, "Always")
        self.assertEqual(withdrawn.previous_id, narrowed.memory_id)
        self.assertEqual(withdrawn.operation, Operation.RETRACT)
        self.assertEqual(withdrawn.belief.claim, narrowed.text)
        self.assertFalse(withdrawn.belief.active)
        self.assertEqual(withdrawn.text, "I withdraw that condition")
        self.assertEqual(withdrawn.refs, (ArgumentRef("3-epictetus", "t1"),))
        self.assertEqual(withdrawn.trigger, ArgumentRef("2-epicurus", "p1"))
        current = self.runtime.private_memories_for("epictetus")
        self.assertEqual(self.retrieval_scope().private, current)
        self.assertEqual(len(current), 3)
        self.assertTrue(all(r.ownership.kind is RecordKind.PEER_READING for r in current))
        self.assertEqual(select_memories(self.retrieval_scope()).active_beliefs, ())

    def test_only_the_selected_assumption_gets_a_new_version(self):
        first = self.opening(assumption=True)
        second = self.advance(first.beliefs_after, "clarify", "Choice requires awareness", ref="a1")
        self.advance(second.beliefs_after, "retain", ref="a1")
        thesis, = self.runtime.belief_history_for("epictetus", "1-epictetus/t1")
        old, new = self.runtime.belief_history_for("epictetus", "1-epictetus/a1")
        self.assertEqual(thesis.text, "Always")
        self.assertEqual(old.refs, (ArgumentRef("1-epictetus", "a1"),))
        self.assertEqual(new.refs, (ArgumentRef("2-epictetus", "t1"),))
        self.assertEqual(new.previous_id, old.memory_id)
        self.assertEqual(new.belief.id, old.belief.id)
        self.assertEqual(new.belief.role, old.belief.role)
        selection = select_memories(self.retrieval_scope(), top_k=1)
        self.assertEqual(set(selection.active_beliefs), {thesis, new})
        self.assertEqual(selection.history, ())

    def test_stale_belief_snapshot_cannot_fork_committed_history(self):
        first = self.opening()
        self.advance(first.beliefs_after, "narrow", "Only if lucid")
        prior = self.runtime.belief_history_for("epictetus")
        with self.assertRaisesRegex(ValueError, "stale belief"):
            self.advance(first.beliefs_after, "replace", "A stale replacement")
        self.assertEqual(self.runtime.belief_history_for("epictetus"), prior)
        self.assertEqual(self.runtime.next_round, 3)

    def test_mismatched_trigger_or_after_snapshot_rejects_the_change(self):
        first = self.opening()
        previous = tuple(v for actor in self.runtime.ids for v in self.runtime.belief_history_for(actor))
        second = self.advance(first.beliefs_after, "narrow", "Only if lucid")
        a, b = second.results
        wrong = replace(a, revision=replace(a.revision, trigger_ref="i1"))
        for altered in (replace(second, results=(wrong, b)), replace(second, beliefs_after=first.beliefs_after)):
            with self.assertRaises(ValueError):
                extract_private_memories(self.runtime.memory_access, altered, previous)

    def test_replay_rejects_broken_predecessor_and_substituted_peer_focus(self):
        first = self.opening()
        second = self.advance(first.beliefs_after, "clarify", "I mean moral happiness")
        opening, changed = self.runtime.belief_history_for("epictetus")
        peer, = self.runtime.belief_history_for("epicurus")
        third = self.advance(second.beliefs_after, "retain")
        for changes in (dict(previous_id=peer.memory_id), dict(version=4),
                        dict(trigger=ArgumentRef("1-epicurus", "i1")),
                        dict(text="Words the speaker never used")):
            previous = (opening, peer, replace(changed, **changes))
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                extract_private_memories(self.runtime.memory_access, third, previous)

    def test_checkpoint_failure_and_resume_preserve_exactly_one_chain(self):
        with TemporaryDirectory() as folder:
            store = DebateStore(Path(folder) / "debate.db", "alice")
            roster = tuple(StoredParticipant(p.profile, p.profile.agent_id) for p in self.roster)
            store.create("changes", "Pain?", "decentralized", roster, config={})
            checkpoint = RoundCheckpoint(store, "changes")
            self.runtime = self.start(checkpoint=checkpoint)
            first = self.opening()
            second = self.advance(first.beliefs_after, "replace", "Sometimes")
            prior = self.runtime.belief_history_for("epictetus")
            with patch.object(checkpoint, "commit", side_effect=RuntimeError("write failed")):
                with self.assertRaisesRegex(RuntimeError, "write failed"):
                    self.advance(second.beliefs_after, "retract", "I withdraw")
            self.assertEqual(self.runtime.belief_history_for("epictetus"), prior)
            self.client.reset_mock()
            self.runtime = self.start(checkpoint=checkpoint, resume=True)
            self.client.complete.assert_not_called()
            self.assertEqual(self.runtime.belief_history_for("epictetus"), prior)
            self.advance(self.runtime.restored[-1].beliefs_after, "retract", "I withdraw")
            restored = self.start(checkpoint=checkpoint, resume=True)
            history = restored.belief_history_for("epictetus")
            self.assertEqual(history, self.runtime.belief_history_for("epictetus"))
            self.assertEqual(history[:-1], prior)
            self.assertEqual(history[-1].version, 3)
            self.assertFalse(history[-1].belief.active)
            self.assertEqual(restored.private_memories_for("epictetus"),
                             self.runtime.private_memories_for("epictetus"))
