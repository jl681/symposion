import unittest
from dataclasses import replace

from symposion.mas.communication.messages import DebateMessage
from symposion.mas.memory.ownership import MemoryAccess, Ownership, RecordKind
from symposion.mas.memory.records import ArgumentRef, MemoryRecord
from tests.fixtures.arguments import valid_argument


class DebateMemoryTests(unittest.TestCase):
    def setUp(self):
        first = valid_argument(("source_a",))
        second = valid_argument(("source_b",))
        second = replace(second, inferences=(replace(second.inferences[0], id="i2"),))
        self.a = DebateMessage("1-a", 1, "a", ("b",), "opening", first.render(),
                               passage_ids=first.passage_ids, argument=first)
        self.b = DebateMessage("1-b", 1, "b", ("a",), "opening", second.render(),
                               passage_ids=second.passage_ids, argument=second)
        self.access = MemoryAccess("u", "d", ("a", "b"), "decentralized", 3, (self.a, self.b))
        owner = Ownership("u", "d", 2, RecordKind.PEER_READING, "a", "b", ("1-b",))
        self.reading = MemoryRecord("reading", owner, "B invokes fallibility.",
                                    (ArgumentRef("1-b", "p1"),))

    def test_reading_distinguishes_author_round_and_original_speaker(self):
        self.reading.check_write(self.access, "a")
        source, = self.reading.sources_for(self.access, "a")
        self.assertEqual((source.sender_id, source.round_id, source.passage_ids),
                         ("b", 1, ("source_b",)))
        self.assertEqual(self.reading.ownership.round_id, 2)
        for actor in ("b", "chair", "user", "@runtime"):
            with self.subTest(actor=actor), self.assertRaises(PermissionError):
                self.reading.sources_for(self.access, actor)
            with self.assertRaises(PermissionError):
                self.reading.check_write(self.access, actor)

    def test_focus_must_be_valid_in_the_specific_message(self):
        for ref in ("i1", "t1", "q1"):
            invalid = replace(self.reading, refs=(ArgumentRef("1-b", ref),))
            with self.subTest(ref=ref), self.assertRaises(ValueError):
                invalid.check_write(self.access, "a")
            with self.assertRaises(ValueError):
                invalid.sources_for(self.access, "a")
        inference = replace(self.reading, refs=(ArgumentRef("1-b", "i2"),))
        inference.check_write(self.access, "a")
        plain = replace(self.b, argument=None, body="Plain opening.")
        with self.assertRaises(ValueError):
            inference.check_write(replace(self.access, completed=(self.a, plain)), "a")

    def test_reject_invalid_links_before_resolution(self):
        for changes in (dict(memory_id=""), dict(text=" "), dict(refs=()),
                        dict(refs=self.reading.refs * 2), dict(refs=list(self.reading.refs)),
                        dict(refs=(ArgumentRef("1-a", "p1"),))):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                replace(self.reading, **changes)
        for message, ref in (("", "p1"), ("1-b", "source_b"), ("1-b", None)):
            with self.assertRaises(ValueError):
                ArgumentRef(message, ref)

    def test_evidence_must_be_visible_when_the_memory_was_written(self):
        for changes in (dict(round_id=1), dict(round_id=3), dict(user_id="other"),
                        dict(debate_id="other"), dict(subject_id="a")):
            invalid = replace(self.reading, ownership=replace(self.reading.ownership, **changes))
            with self.subTest(changes=changes), self.assertRaises(PermissionError):
                invalid.check_write(self.access, "a")
        with self.assertRaises(PermissionError):
            self.reading.sources_for(replace(self.access, completed=(self.a,)), "a")

    def test_belief_requires_own_claim_even_if_peer_evidence_is_visible(self):
        owner = Ownership("u", "d", 1, RecordKind.BELIEF, "a", "a", ("1-a",))
        belief = MemoryRecord("belief", owner, self.a.argument.thesis.text,
                              (ArgumentRef("1-a", "t1"),))
        belief.check_write(self.access, "a")
        for ref in ("p1", "q1", "i1"):
            with self.subTest(ref=ref), self.assertRaises(ValueError):
                replace(belief, refs=(ArgumentRef("1-a", ref),)).check_write(self.access, "a")
        peer = replace(owner, round_id=2, source_ids=("1-b",))
        self.assertTrue(self.access.can_write("a", peer))
        with self.assertRaises(ValueError):
            replace(belief, ownership=peer, refs=(ArgumentRef("1-b", "t1"),)).check_write(
                self.access, "a")

    def test_shared_sources_keep_local_ids_and_follow_delivery_routes(self):
        a, b = (replace(m, endorsed_refs=("t1",)) for m in self.access.completed)
        access = replace(self.access, completed=(a, b))
        owner = Ownership("u", "d", 1, RecordKind.AGREEMENT, "@runtime", "d", ("1-b", "1-a"))
        refs = (ArgumentRef("1-b", "t1"), ArgumentRef("1-a", "t1"))
        shared = MemoryRecord("shared", owner, self.a.argument.thesis.text, refs)
        with self.assertRaisesRegex(ValueError, "endorsement"):
            shared.check_write(self.access, "@runtime")
        shared.check_write(access, "@runtime")
        self.assertEqual(shared.sources_for(access, "a"), (b, a))
        with self.assertRaises(ValueError):
            replace(shared, refs=refs[:1]).check_write(access, "@runtime")
        with self.assertRaises(ValueError):
            replace(shared, refs=(refs[0], ArgumentRef("1-a", "i2"))).check_write(
                access, "@runtime")
        with self.assertRaises(PermissionError):
            shared.check_write(access, "chair")
        openings = tuple(replace(m, recipient_ids=("chair",)) for m in access.completed)
        central = replace(access, topology="centralized", completed=openings)
        self.assertEqual(shared.sources_for(central, "chair"), openings[::-1])
        with self.assertRaises(PermissionError):
            shared.sources_for(central, "a")
        with self.assertRaises(PermissionError):
            self.reading.check_write(central, "a")

    def test_issue_can_reference_a_public_question(self):
        owner = Ownership("u", "d", 1, RecordKind.ISSUE, "@runtime", "d", ("1-a",))
        issue = MemoryRecord("issue", owner, self.a.argument.questions[0].text,
                             (ArgumentRef("1-a", "q1"),))
        issue.check_write(self.access, "@runtime")
        self.assertEqual(issue.sources_for(self.access, "b"), (self.a,))

    def test_independent_history_and_user_grants_need_no_publication(self):
        access = replace(self.access, topology="independent", completed=())
        history = Ownership("u", "d", 1, RecordKind.HISTORY, "a", "a")
        private = MemoryRecord("turn", history, "My opening.")
        private.check_write(access, "a")
        self.assertEqual(private.sources_for(access, "a"), ())
        view = Ownership("u", "d", 1, RecordKind.USER_VIEW, "user", "user", readers=("b",))
        granted = MemoryRecord("view", view, "I support free speech.")
        granted.check_write(access, "user")
        self.assertEqual(granted.sources_for(access, "b"), ())
        with self.assertRaises(PermissionError):
            granted.sources_for(access, "a")
