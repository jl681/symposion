import unittest
from dataclasses import replace

from symposion.mas.communication.messages import AssignmentMessage, DebateMessage, build_inbox
from tests.fixtures.arguments import valid_argument


class RoutingTests(unittest.TestCase):
    def setUp(self):
        graph = valid_argument()
        self.a = DebateMessage("1-a", 1, "a", ("chair",), "opening", graph.render(),
                               argument=graph, passage_ids=graph.passage_ids)
        self.b = replace(self.a, id="1-b", sender_id="b")
        self.to_a = AssignmentMessage.from_opening(self.b, "a", "p1", "scope")
        self.to_b = AssignmentMessage.from_opening(self.a, "b", "t1", "evidence")
        self.snapshot = (self.to_b, self.b, self.to_a, self.a)

    def inbox(self, key, snapshot, round_id=2):
        return build_inbox(key, snapshot, round_id=round_id, topology="centralized")

    def test_visibility_at_round_boundary(self):
        for key in ("chair", "a", "b"):
            self.assertEqual(self.inbox(key, self.snapshot, 1), ())
        self.assertEqual(self.inbox("chair", self.snapshot), (self.a, self.b))
        self.assertEqual(self.inbox("a", self.snapshot), (self.to_a,))
        self.assertEqual(self.inbox("b", reversed(self.snapshot)), (self.to_b,))
        self.assertEqual(self.inbox("c", self.snapshot), ())

    def test_topology_cannot_be_bypassed_by_address(self):
        for recipients in (("b",), ("chair", "b")):
            with self.assertRaises(ValueError):
                self.inbox("b", [replace(self.a, recipient_ids=recipients)])
        with self.assertRaises(ValueError):
            build_inbox("chair", [self.a], round_id=2)
        with self.assertRaises(ValueError):
            build_inbox("a", self.snapshot, round_id=2, topology="unknown")

    def test_assignment_requires_accessible_source_and_recipient(self):
        for snapshot in ((self.a, self.to_a), (self.b, self.to_a),
                         (self.a, self.b, replace(self.to_a, round_id=2)),
                         (self.a, self.b, replace(self.to_a, payload=replace(
                             self.to_a.payload, source_message=self.a.id)))):
            with self.subTest(ids=[m.id for m in snapshot]), self.assertRaises(ValueError):
                self.inbox("a", snapshot, 3)

    def test_duplicate_id_or_second_assignment_rejected(self):
        for extra in (self.a, replace(self.to_a, id="another")):
            with self.assertRaises(ValueError):
                self.inbox("b", self.snapshot + (extra,))
