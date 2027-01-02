import json
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from symposion.agent.policy import parse_action
from symposion.agent.tools import InvalidAnswer, tools_for
from symposion.mas.communication.messages import DebateMessage
from symposion.mas.memory.ownership import MemoryAccess, RecordKind
from symposion.mas.memory.records import ArgumentRef
from symposion.mas.memory.shared import extract_shared_memories
from symposion.mas.persistence.checkpoint import RoundCheckpoint
from symposion.mas.persistence.serialization import PrivateTurn, dumps, loads
from symposion.mas.persistence.storage import DebateStore, StoredParticipant
from symposion.mas.runtime import OrchestrationRuntime
from tests.fixtures.arguments import valid_argument
from tests.fixtures.debates import choose, draft_args, structured_call, structured_turn, summary
from tests.fixtures.responses import response
from tests.fixtures.structured_exchange import StructuredExchangeTestCase


def opening(actor, peer, *endorsed):
    graph = valid_argument((f"source_{actor}",))
    return DebateMessage(f"1-{actor}", 1, actor, (peer,), "opening", graph.render(),
                         argument=graph, passage_ids=graph.passage_ids, endorsed_refs=endorsed)


class SharedMemoryTests(StructuredExchangeTestCase):
    def setUp(self):
        super().setUp()
        self.routes = {"epictetus": "epicurus", "epicurus": "epictetus"}
        self.a = opening("a", "b", "t1", "a1")
        self.b = opening("b", "a", "a1")
        self.access = MemoryAccess("u", "d", ("a", "b"), "decentralized", 2, (self.a, self.b))

    def start(self, topology="decentralized", **options):
        return OrchestrationRuntime("Pain?", self.roster, self.client, topology=topology,
                                    structured=True, **options)

    def turns(self, *, refs=(), texts=("Choice matters.", "Choice matters.")):
        return [call for key, text in zip(self.keys, texts)
                for call in structured_turn(key, text, refs, endorsed=("t1",))]

    def test_questions_preserve_each_origin_and_agreement_intersects_exact_claims(self):
        graph = self.b.argument
        nodes = tuple(replace(n, id="p2", role="premise") if n.id == "a1" else n for n in graph.nodes)
        step = replace(graph.inferences[0], premises=("p1", "p2"))
        graph = replace(graph, nodes=nodes, inferences=(step,))
        b = replace(self.b, argument=graph, body=graph.render(), endorsed_refs=("p2",))
        access = replace(self.access, completed=(b, self.a))
        first, second, agreement = records = extract_shared_memories(access)
        self.assertEqual(records, extract_shared_memories(replace(access, completed=(self.a, b))))
        self.assertEqual(len({r.memory_id for r in records}), 3)
        self.assertEqual([r.ownership.kind for r in records],
                         [RecordKind.ISSUE, RecordKind.ISSUE, RecordKind.AGREEMENT])
        self.assertEqual(first.refs, (ArgumentRef("1-a", "q1"),))
        self.assertEqual(second.refs, (ArgumentRef("1-b", "q1"),))
        self.assertEqual(first.text, self.a.argument.questions[0].text)
        self.assertEqual(agreement.text, "People can always err.")
        self.assertEqual(agreement.refs, (ArgumentRef("1-a", "a1"), ArgumentRef("1-b", "p2")))
        self.assertEqual(agreement.sources_for(access, "b"), (self.a, b))
        self.assertEqual(agreement.ownership.owner_id, "d")
        self.assertEqual(agreement.ownership.author_id, "@runtime")

    def test_validation_rejects_fabricated_evidence_on_write_and_read(self):
        issue, _, agreement = extract_shared_memories(self.access)
        wrong_round = replace(agreement.ownership, round_id=2)
        for forged in (replace(issue, text="An invented question?"),
                       replace(issue, text=self.a.argument.thesis.text, refs=(ArgumentRef("1-a", "t1"),)),
                       replace(agreement, text="A weaker claim."),
                       replace(agreement, ownership=wrong_round),
                       replace(agreement, refs=(ArgumentRef("1-a", "t1"), *agreement.refs[1:]))):
            access = replace(self.access, next_round=3)
            with self.subTest(forged=forged), self.assertRaises(ValueError):
                forged.check_write(access, "@runtime")
            with self.assertRaises(ValueError):
                forged.sources_for(access, "b")
        with self.assertRaises(PermissionError):
            agreement.sources_for(replace(self.access, user_id="other"), "a")

    def test_reject_invalid_endorsements_at_generation_and_message_boundaries(self):
        registry = tools_for(self.roster[0].profile, structured=True)
        for refs in (("t1", "t1"), ("q1",), ("i1",), ("p1",), ("a9",)):
            with self.subTest(refs=refs), self.assertRaises(ValueError):
                replace(self.a, endorsed_refs=refs)
            with self.assertRaises(InvalidAnswer):
                parse_action(structured_call("Claim", self.keys[0], endorsed=refs),
                             retrieval=True, agentic=True, registry=registry)
        with self.assertRaises(ValueError):
            replace(self.b, argument=None, body="I agree.")

    def test_no_inference_from_partial_plain_or_unendorsed_messages(self):
        for b in (replace(self.b, endorsed_refs=()),
                  replace(self.b, body="I agree.", argument=None, endorsed_refs=())):
            records = extract_shared_memories(replace(self.access, completed=(self.a, b)))
            self.assertTrue(all(r.ownership.kind is RecordKind.ISSUE for r in records))
        c = opening("c", "a")
        access = replace(self.access, agents=("a", "b", "c"), completed=(self.a, self.b, c))
        self.assertEqual([r.ownership.kind for r in extract_shared_memories(access)],
                         [RecordKind.ISSUE] * 3)
        with self.assertRaises(ValueError):
            extract_shared_memories(replace(access, completed=(self.a, self.b)))

    def test_same_draft_claim_becomes_shared_only_with_two_explicit_endorsements(self):
        for second in (False, True):
            with self.subTest(second=second):
                runtime = self.start(exchange_options={"question_addressing": True})
                calls = []
                for key, peer, endorse in zip(self.keys, self.routes.values(), (True, second), strict=True):
                    calls.extend(structured_turn(key, "Opening")[:2])
                    args = draft_args("Choice matters.", key, addressed_to=peer, endorse=endorse)
                    calls.append(response("answer", **args))
                self.client.complete.side_effect = calls
                batch = runtime.run_round("opening", recipients=self.routes)
                self.assertTrue(batch.complete)
                self.assertEqual([m.endorsed_refs for m in batch.messages], [("t1",), ("t1",) if second else ()])
                shared = runtime.shared_memories_for("epictetus")
                self.assertEqual([r.ownership.kind for r in shared[:2]], [RecordKind.ISSUE] * 2)
                self.assertEqual([r.text for r in shared[2:]], ["Choice matters."] if second else [])
                if second:
                    self.assertEqual(shared[2].refs,
                                     (ArgumentRef("1-epictetus", "t1"), ArgumentRef("1-epicurus", "t1")))

    def test_agree_acts_private_readings_and_near_matches_cannot_prove_agreement(self):
        runtime = self.start()
        self.client.complete.side_effect = self.turns(texts=("Always.", "Almost always."))
        runtime.run_round("opening", recipients=self.routes)
        calls = []
        for key in self.keys:
            calls.extend([summary(reason="Private claim"), choose("agree")])
            calls.extend(structured_turn(key, "Always.", ("p1",)))
        self.client.complete.side_effect = calls
        second = runtime.run_round("response", recipients=self.routes, peer_understanding=True,
                                   dialogue_acts=True)
        self.assertTrue(second.complete)
        shared = runtime.shared_memories_for("epictetus")
        self.assertEqual([r.ownership.kind for r in shared], [RecordKind.ISSUE] * 4)
        self.assertNotIn("Private claim", str(shared))
        self.assertEqual(self.client.complete.call_count, 16)

    def test_topology_cannot_expand_source_visibility(self):
        for topology, routes, speaker_count, chair_count in (
            ("independent", None, 0, 0),
            ("centralized", {k: "chair" for k in self.routes}, 1, 3),
            ("hybrid", {k: (v, "chair") for k, v in self.routes.items()}, 3, 3),
            ("decentralized", self.routes, 3, 0),
        ):
            with self.subTest(topology=topology):
                runtime = self.start(topology)
                self.client.complete.side_effect = self.turns()
                self.assertTrue(runtime.run_round("opening", recipients=routes).complete)
                for actor in runtime.ids:
                    shared = runtime.shared_memories_for(actor)
                    self.assertEqual(len(shared), speaker_count)
                    if topology == "centralized":
                        self.assertEqual(shared[0].ownership.source_ids, (f"1-{actor}",))
                self.assertEqual(len(runtime.shared_memories_for("chair")), chair_count)
                self.assertEqual(runtime.shared_memories_for("user"), ())
                self.assertEqual(runtime.shared_memories_for("unknown"), ())

    def test_legacy_checkpoint_is_silent_and_mismatched_publication_fails(self):
        runtime = self.start()
        self.client.complete.side_effect = self.turns()
        batch = runtime.run_round("opening", recipients=self.routes)
        message = batch.messages[0]
        raw = json.loads(dumps(message))
        del raw["payload"]["endorsed_refs"]
        old = loads(json.dumps(raw), DebateMessage)
        self.assertEqual(old.endorsed_refs, ())
        state = PrivateTurn("Pain?", batch.results[0])
        legacy = json.loads(dumps(state))
        del legacy["payload"]["result"]["answer"]["endorsed_refs"]
        restored = loads(json.dumps(legacy), PrivateTurn, messages=(old,))
        self.assertEqual(restored.result.answer.endorsed_refs, ())
        with self.assertRaisesRegex(ValueError, "differs from publication"):
            loads(json.dumps(legacy), PrivateTurn, messages=(message,))

    def test_partial_generation_cannot_publish_the_successful_speakers_issue(self):
        runtime = self.start()
        self.client.complete.side_effect = self.turns()[:3] + [OSError("offline")]
        self.assertFalse(runtime.run_round("opening", recipients=self.routes).complete)
        self.assertEqual(runtime.shared_memories_for("@runtime"), ())

    def test_resume_rebuilds_history_and_failed_commit_adds_nothing(self):
        with TemporaryDirectory() as folder:
            store = DebateStore(Path(folder) / "debate.db", "alice")
            roster = tuple(StoredParticipant(p.profile, p.profile.agent_id) for p in self.roster)
            store.create("shared", "Pain?", "decentralized", roster, config={})
            checkpoint = RoundCheckpoint(store, "shared")
            runtime = self.start(checkpoint=checkpoint)
            self.client.complete.side_effect = self.turns() + self.turns(
                refs=("p1",), texts=("Choice matters.", "Choice alone matters."))
            runtime.run_round("opening", recipients=self.routes)
            runtime.run_round("objection", recipients=self.routes)
            shared = runtime.shared_memories_for("epictetus")
            self.assertEqual(len(shared), 5)
            self.assertEqual(shared[2].ownership.kind, RecordKind.AGREEMENT)
            self.assertEqual(len(runtime.shared_memories_for("epictetus", round_id=2)), 2)
            self.assertEqual(self.client.complete.call_count, 12)
            self.client.complete.side_effect = self.turns(refs=("p1",))
            with patch.object(checkpoint, "commit", side_effect=RuntimeError("write failed")):
                with self.assertRaisesRegex(RuntimeError, "write failed"):
                    runtime.run_round("reply", recipients=self.routes)
            self.assertEqual(runtime.shared_memories_for("epictetus"), shared)
            self.client.complete.reset_mock()
            resumed = self.start(checkpoint=checkpoint, resume=True)
            self.assertEqual(resumed.shared_memories_for("epicurus"), shared)
            self.assertEqual(resumed.shared_memories_for("epicurus", round_id=3), ())
            self.client.complete.assert_not_called()
