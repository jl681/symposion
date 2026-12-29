from dataclasses import replace

from symposion.mas.memory.ownership import RecordKind
from symposion.mas.memory.private import extract_private_memories
from symposion.mas.memory.records import ArgumentRef
from symposion.mas.runtime import OrchestrationRuntime
from tests.fixtures.debates import choose, structured_turn, summary
from tests.fixtures.responses import response
from tests.fixtures.structured_exchange import StructuredExchangeTestCase


class PrivateMemoryTests(StructuredExchangeTestCase):
    def setUp(self):
        super().setUp()
        self.events = []
        self.runtime = OrchestrationRuntime("Pain?", self.roster, self.client, structured=True,
                                            topology="decentralized", on_event=self.events.append)
        self.routes = {"epictetus": "epicurus", "epicurus": "epictetus"}
        self.a, self.b = self.keys

    def opening(self, *, track_beliefs=True):
        self.client.complete.side_effect = structured_turn(self.a, "Always") + structured_turn(
            self.b, "Never")
        return self.runtime.run_round("opening", recipients=self.routes,
                                      beliefs={} if track_beliefs else None)

    def objection(self):
        self.client.complete.side_effect = (
            [summary()] + structured_turn(self.a, "I agree", ("p1",))
            + [summary()] + structured_turn(self.b, "I agree", ("p1",)))
        return self.runtime.run_round("objection", recipients=self.routes, peer_understanding=True)

    def test_private_projection_preserves_qualifications_and_adds_no_calls(self):
        first = self.opening()
        initial, = self.runtime.private_memories_for("epictetus")
        self.assertEqual(initial.ownership.kind, RecordKind.BELIEF)
        self.assertEqual(initial.text, "Always")
        self.assertEqual(initial.refs, (ArgumentRef("1-epictetus", "t1"),))
        calls = []
        for actor, key in zip(self.runtime.ids, self.keys):
            calls.extend([
                response("read_peer", thesis="A peer's position", reason=f"Private to {actor}",
                         focus_ref="i1", qualifications="Only when lucid", uncertainty="Duration unclear"),
                response("revise_belief", belief_id=f"1-{actor}/t1", operation="retain",
                         statement="", reason="No change"),
                choose("agree"),
            ])
            calls.extend(structured_turn(key, "An agreement on one point", ("i1",)))
        self.client.complete.side_effect = calls
        second = self.runtime.run_round("response", recipients=self.routes, beliefs=first.beliefs_after,
                                        peer_understanding=True, dialogue_acts=True)
        self.assertTrue(second.complete)
        self.assertEqual(self.client.complete.call_count, 18)
        self.assertEqual(sum(r.metrics["llm_calls"] for r in first.results + second.results), 18)
        own, reading = self.runtime.private_memories_for("epictetus")
        self.assertEqual(own, initial)
        self.assertEqual(reading.ownership.kind, RecordKind.PEER_READING)
        self.assertEqual(reading.ownership.author_id, "epictetus")
        self.assertEqual(reading.ownership.subject_id, "epicurus")
        self.assertEqual(reading.ownership.round_id, 2)
        self.assertEqual(reading.refs, (ArgumentRef("1-epicurus", "i1"),))
        self.assertEqual(reading.sources_for(self.runtime.memory_access, "epictetus"), (first.messages[1],))
        for detail in ("A peer's position", "Private to epictetus", "Only when lucid", "Duration unclear"):
            self.assertIn(detail, reading.text)
        self.assertNotIn("Private to epictetus", str(self.runtime.private_memories_for("epicurus")))
        self.assertNotIn("Private to", str(second.messages))
        self.assertNotIn("Private to", str(self.events))
        for actor in ("user", "chair", "@runtime", "unknown"):
            self.assertEqual(self.runtime.private_memories_for(actor), ())

    def test_public_words_alone_do_not_create_commitments(self):
        self.opening(track_beliefs=False)
        self.assertEqual(self.runtime.private_memories_for("epictetus"), ())
        self.objection()
        for actor in self.runtime.ids:
            reading, = self.runtime.private_memories_for(actor)
            self.assertEqual(reading.ownership.kind, RecordKind.PEER_READING)
            self.assertNotIn("I agree", reading.text)
            self.assertNotIn("Uncertainty", reading.text)

    def test_reading_only_update_keeps_prior_beliefs_scoped_to_the_same_debate(self):
        self.opening()
        prior, = self.runtime.private_memories_for("epictetus")
        second = self.objection()
        self.assertIn(prior, self.runtime.private_memories_for("epictetus"))
        for changes in (dict(user_id="other"), dict(debate_id="other"), dict(round_id=2)):
            foreign = replace(prior, ownership=replace(prior.ownership, **changes))
            with self.subTest(changes=changes), self.assertRaisesRegex(ValueError, "earlier private"):
                extract_private_memories(self.runtime.memory_access, second, (foreign,))

    def test_current_view_omits_withdrawn_claim_and_uses_revised_source(self):
        first = self.opening()
        self.client.complete.side_effect = (
            [summary(), response("revise_belief", belief_id="1-epictetus/t1", operation="retract",
                                 statement="I withdraw", reason="Counterexample"), choose("concede")]
            + structured_turn(self.a, "I withdraw", ("p1",))
            + [summary(), response("revise_belief", belief_id="1-epicurus/t1", operation="narrow",
                                   statement="Only sometimes", reason="Scope"), choose("revise")]
            + structured_turn(self.b, "Only sometimes", ("p1",)))
        second = self.runtime.run_round("response", recipients=self.routes, beliefs=first.beliefs_after,
                                        peer_understanding=True, dialogue_acts=True)
        self.assertFalse(second.beliefs_after["epictetus"][0].active)
        reading, = self.runtime.private_memories_for("epictetus")
        self.assertEqual(reading.ownership.kind, RecordKind.PEER_READING)
        changed, _ = self.runtime.private_memories_for("epicurus")
        self.assertEqual(changed.text, "Only sometimes")
        self.assertEqual(changed.ownership.round_id, 2)
        self.assertEqual(changed.refs, (ArgumentRef("2-epicurus", "t1"),))

    def test_incomplete_round_publishes_no_private_readings(self):
        self.opening(track_beliefs=False)
        self.client.complete.side_effect = (
            [summary()] + structured_turn(self.a, "Valid", ("p1",)) + [summary(), OSError("offline")])
        failed = self.runtime.run_round("objection", recipients=self.routes, peer_understanding=True)
        self.assertFalse(failed.complete)
        self.assertIsNotNone(failed.results[0].reading)
        with self.assertRaisesRegex(ValueError, "incomplete"):
            extract_private_memories(self.runtime.memory_access, failed)
        for actor in self.runtime.ids:
            self.assertEqual(self.runtime.private_memories_for(actor), ())

    def test_extraction_rejects_wrong_source_text_and_reading_identity(self):
        first = self.opening()
        belief, = first.beliefs_after["epictetus"]
        for changes in (dict(claim="Never"), dict(source_message="1-epicurus"),
                        dict(source_message="missing")):
            altered = dict(first.beliefs_after, epictetus=(replace(belief, **changes),))
            with self.subTest(changes=changes), self.assertRaises((ValueError, PermissionError)):
                extract_private_memories(self.runtime.memory_access, replace(first, beliefs_after=altered))
        second = self.objection()
        a, b = second.results
        for changes in (dict(focus_ref="i1"), dict(reader_id="epicurus"),
                        dict(sender_id="epictetus"), dict(reason=" ")):
            altered = replace(a, reading=replace(a.reading, **changes))
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                extract_private_memories(self.runtime.memory_access, replace(second, results=(altered, b)))
