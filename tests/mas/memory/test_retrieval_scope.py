from dataclasses import replace

from symposion.mas.communication.context import AgentContext
from symposion.mas.communication.messages import AssignmentMessage
from symposion.mas.deliberation.understanding import PeerReading
from symposion.mas.memory.ownership import RecordKind
from symposion.mas.memory.ranking import Match, select_memories
from symposion.mas.memory.records import ArgumentRef
from symposion.mas.memory.retrieval import build_scope
from symposion.mas.runtime import OrchestrationRuntime
from tests.fixtures.debates import choose, opening, structured_turn, summary
from tests.fixtures.structured_exchange import StructuredExchangeTestCase


class RetrievalScopeTests(StructuredExchangeTestCase):
    routes = {"epictetus": "epicurus", "epicurus": "epictetus"}

    def start(self, topology="decentralized", *, structured=True):
        return OrchestrationRuntime("Pain?", self.roster, self.client, topology=topology,
                                    structured=structured)

    def publish(self, runtime, *, beliefs=None):
        routes = {
            "independent": None,
            "decentralized": self.routes,
            "centralized": dict.fromkeys(runtime.ids, "chair"),
            "hybrid": {actor: (peer, "chair") for actor, peer in self.routes.items()},
        }
        self.client.complete.side_effect = [
            call for key in self.keys for call in structured_turn(key, "Choice matters.", endorsed=("t1",))]
        first = runtime.run_round("opening", recipients=routes[runtime.topology], beliefs=beliefs)
        self.assertTrue(first.complete)
        return first

    def context(self, runtime, *, actor="epictetus", stage="response", assignments=()):
        return AgentContext(runtime.question, actor, runtime.next_round, stage,
                            runtime.memory_access.inbox(actor, assignments))

    def test_opening_and_independent_self_critique_have_no_peer_or_derived_records(self):
        runtime = self.start("independent")
        context = self.context(runtime, stage="opening")
        scope = runtime.retrieval_scope("epictetus", context)
        self.assertEqual((scope.query.question, scope.query.stage), ("Pain?", "opening"))
        self.assertEqual((scope.query.message_id, scope.private, scope.shared), (None, (), ()))
        for actor in ("user", "chair", "@runtime", "unknown"):
            with self.subTest(actor=actor), self.assertRaises(ValueError):
                runtime.retrieval_scope(actor, replace(context, agent_id=actor))
        self.client.complete.assert_not_called()
        self.publish(runtime)
        followup = self.context(runtime, stage="self_critique")
        scope = runtime.retrieval_scope("epictetus", followup)
        self.assertEqual((scope.query.stage, scope.query.focus, scope.private, scope.shared),
                         ("self_critique", None, (), ()))
        self.assertEqual(select_memories(scope).history, ())
        with self.assertRaisesRegex(ValueError, "round"):
            runtime.retrieval_scope("epictetus", context)

    def test_plain_peer_target_has_no_invented_node(self):
        runtime = self.start(structured=False)
        self.client.complete.side_effect = [call for key in self.keys for call in opening(key, 4)]
        first = runtime.run_round("opening", recipients=self.routes)
        context = self.context(runtime, stage="objection")
        query = runtime.retrieval_scope("epictetus", context).query
        self.assertEqual((query.message_id, query.focus, query.focus_text),
                         ("1-epicurus", None, first.messages[1].body))

    def test_same_assignment_does_not_grant_same_access_to_both_openings(self):
        queries = []
        for topology in ("centralized", "hybrid"):
            with self.subTest(topology=topology):
                runtime = self.start(topology)
                peer = self.publish(runtime).messages[1]
                task = AssignmentMessage.from_opening(peer, "epictetus", "p1", "counterexample")
                context = self.context(runtime, assignments=(task,))
                scope = runtime.retrieval_scope("epictetus", context)
                queries.append(scope.query)
                self.assertEqual(scope.query.focus, ArgumentRef(peer.id, "p1"))
                self.assertEqual(scope.query.challenge, "counterexample")
                self.assertEqual(scope.query.focus_text, task.payload.excerpt)
                self.assertNotIn(peer.argument.thesis.text, repr(scope.query))
                expected = [(RecordKind.ISSUE, ("1-epictetus",))]
                if topology == "hybrid":
                    expected.extend([(RecordKind.ISSUE, ("1-epicurus",)),
                                     (RecordKind.AGREEMENT, ("1-epictetus", "1-epicurus"))])
                self.assertEqual([(r.ownership.kind, r.ownership.source_ids) for r in scope.shared], expected)
                with self.assertRaises(ValueError):
                    runtime.retrieval_scope("epictetus", replace(context, inbox=(task, replace(
                        peer, recipient_ids=("epictetus",)))))
                if topology == "hybrid":
                    with self.assertRaisesRegex(ValueError, "assignment"):
                        runtime.retrieval_scope("epictetus", replace(context, inbox=(peer,)))
                else:
                    fake = replace(task, payload=replace(task.payload, excerpt="Invented"))
                    with self.assertRaisesRegex(ValueError, "excerpt"):
                        runtime.retrieval_scope("epictetus", replace(context, inbox=(fake,)))
        self.assertEqual(*queries)

    def test_matching_assignment_does_not_make_a_hidden_agreement_retrievable(self):
        for topology in ("centralized", "hybrid"):
            with self.subTest(topology=topology):
                runtime = self.start(topology)
                peer = self.publish(runtime).messages[1]
                task = AssignmentMessage.from_opening(peer, "epictetus", "t1", "scope")
                context = self.context(runtime, assignments=(task,))
                scope = runtime.retrieval_scope("epictetus", context)
                result = select_memories(scope)
                if topology == "centralized":
                    self.assertEqual(result.history, ())
                    self.assertEqual([s.sender_id for s in scope.sources], ["epictetus"])
                else:
                    hit, = result.history
                    self.assertEqual(hit.match, Match.FOCUS)
                    self.assertEqual(hit.record.ownership.kind, RecordKind.AGREEMENT)
                    self.assertEqual({s.sender_id for s in hit.sources}, set(runtime.ids))

    def test_focus_uses_public_node_or_inference_in_the_selected_message(self):
        runtime = self.start()
        peer = self.publish(runtime, beliefs={}).messages[1]
        context = self.context(runtime)
        scope = runtime.retrieval_scope("epictetus", context)
        self.assertEqual(scope.query.focus, ArgumentRef(peer.id, "t1"))
        self.assertEqual(scope.query.focus_text, peer.argument.thesis.text)
        self.assertEqual([m.ownership.author_id for m in scope.private], ["epictetus"])
        reading = PeerReading("epictetus", "epicurus", peer.id, "p1", "Private", "Private", "", "")
        selected = runtime.retrieval_scope("epictetus", context, reading=reading)
        self.assertEqual(selected.query.focus_text, f"Evidence from {self.keys[1]}.")
        self.assertEqual(selected.private, scope.private)
        query = runtime.retrieval_scope("epictetus", context, reading=replace(reading, focus_ref="i1")).query
        self.assertEqual(query.focus, ArgumentRef(peer.id, "i1"))
        self.assertIn(peer.argument.inferences[0].warrant, query.focus_text)
        self.assertIn(selected.query.focus_text, query.focus_text)
        self.assertIn(peer.argument.thesis.text, query.focus_text)
        self.assertNotIn("Private", repr(query))
        self.assertEqual(self.client.complete.call_count, 6)
        for change in (dict(reader_id="epicurus"), dict(sender_id="unknown"),
                       dict(message_id="1-epictetus"), dict(focus_ref="q1")):
            with self.subTest(change=change), self.assertRaises(ValueError):
                runtime.retrieval_scope("epictetus", context, reading=replace(reading, **change))
        with self.assertRaises(ValueError):
            runtime.retrieval_scope("epicurus", context)
        with self.assertRaises(ValueError):
            runtime.retrieval_scope("epictetus", replace(context, question="Other?"))

    def test_round_snapshot_and_latest_target_do_not_mix_private_readings(self):
        runtime = self.start()
        self.publish(runtime)
        calls = []
        for actor, key in zip(runtime.ids, self.keys):
            calls.extend([summary("i1", reason=f"Private to {actor}"), choose("agree")])
            calls.extend(structured_turn(key, f"Revised by {actor}", ("i1",)))
        self.client.complete.side_effect = calls
        scopes = []

        from unittest.mock import patch
        from symposion.mas import runtime as orchestration
        execute = orchestration._execute_stage

        def inspect(agent, actions, context, **kwargs):
            scopes.append(runtime.retrieval_scope(context.agent_id, context))
            return execute(agent, actions, context, **kwargs)

        with patch.object(orchestration, "_execute_stage", inspect):
            second = runtime.run_round("response", recipients=self.routes, peer_understanding=True,
                                       dialogue_acts=True)
        self.assertTrue(second.complete)
        self.assertEqual([s.private for s in scopes], [(), ()])
        self.assertEqual([len(s.shared) for s in scopes], [3, 3])
        context = self.context(runtime)
        scope = runtime.retrieval_scope("epictetus", context)
        self.assertEqual(scope.query.focus, ArgumentRef("2-epicurus", "t1"))
        self.assertEqual(scope.query.focus_text, "Revised by epicurus")
        reading, = scope.private
        self.assertEqual(reading.refs, (ArgumentRef("1-epicurus", "i1"),))
        self.assertIn("Private to epictetus", reading.text)
        self.assertNotIn("Private to", repr(scope))
        with self.assertRaisesRegex(ValueError, "reader and target"):
            runtime.retrieval_scope("epictetus", context, reading=second.results[0].reading)

    def test_inaccessible_records_are_filtered_before_source_resolution(self):
        runtime = self.start()
        self.publish(runtime, beliefs={})
        context = self.context(runtime)
        scope = runtime.retrieval_scope("epictetus", context)
        belief, = scope.private
        issue = scope.shared[0]
        changes = (dict(user_id="other"), dict(debate_id="other"), dict(round_id=2))

        def foreign(record):
            return tuple(replace(record, ownership=replace(record.ownership, **change),
                                 refs=(ArgumentRef(record.refs[0].message_id, "z99"),))
                         for change in changes)

        self.assertEqual(build_scope(runtime.memory_access, context, scope.private + foreign(belief),
                                     scope.shared + foreign(issue)), scope)
        bad = replace(issue, text="Different question")
        with self.assertRaisesRegex(ValueError, "match its public source"):
            build_scope(runtime.memory_access, context, (), (bad,))
