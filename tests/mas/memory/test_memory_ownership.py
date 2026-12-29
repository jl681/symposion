import unittest
from dataclasses import replace

from symposion.mas.communication.messages import AssignmentMessage, DebateMessage
from symposion.mas.memory.ownership import MemoryAccess, Ownership, RecordKind, Scope
from tests.fixtures.arguments import valid_argument


class OwnershipTests(unittest.TestCase):
    def setUp(self):
        graph = valid_argument()
        self.a = DebateMessage("1-a", 1, "a", ("b",), "opening", graph.render(),
                               argument=graph, passage_ids=graph.passage_ids)
        self.b = replace(self.a, id="1-b", sender_id="b", recipient_ids=("a",))
        self.access = MemoryAccess("u", "d", ("a", "b"), "decentralized", 3, (self.a, self.b))
        self.reading = Ownership("u", "d", 2, RecordKind.PEER_READING, "a", "b", ("1-b",))
        self.shared = Ownership("u", "d", 1, RecordKind.AGREEMENT, "@runtime", "d",
                                ("1-a", "1-b"))

    def test_private_authorship_and_subject(self):
        for record in (self.reading, Ownership("u", "d", 1, RecordKind.HISTORY, "a", "a"),
                       Ownership("u", "d", 2, RecordKind.BELIEF, "a", "a")):
            self.assertEqual(record.owner_id, "a")
            self.assertTrue(self.access.can_write("a", record))
            self.assertTrue(self.access.can_read("a", record))
            self.assertFalse(self.access.can_publish("a", record))
            for actor in ("b", "chair", "@runtime", "user"):
                self.assertFalse(self.access.can_write(actor, record))
                self.assertFalse(self.access.can_read(actor, record))
        for changes in (dict(source_ids=("1-a",)), dict(round_id=1), dict(source_ids=()),
                        dict(kind=RecordKind.BELIEF)):
            self.assertFalse(self.access.can_write("a", replace(self.reading, **changes)))

    def test_private_belief_cannot_use_simultaneous_peer_publication(self):
        belief = replace(self.reading, kind=RecordKind.BELIEF, subject_id="a")
        self.assertTrue(self.access.can_write("a", belief))
        self.assertFalse(self.access.can_write("a", replace(belief, round_id=1)))

    def test_only_committed_records_in_this_debate(self):
        for record in (self.reading, self.shared,
                       Ownership("u", "d", 1, RecordKind.USER_VIEW, "user", "user")):
            for changes in (dict(user_id="other"), dict(debate_id="other"), dict(round_id=3)):
                foreign = replace(record, **changes)
                self.assertFalse(self.access.can_read(record.author_id, foreign))
                self.assertFalse(self.access.can_write(record.author_id, foreign))

    def test_user_grants_are_explicit(self):
        view = Ownership("u", "d", 1, RecordKind.USER_VIEW, "user", "user", readers=("a",))
        self.assertEqual(view.owner_id, "u")
        self.assertTrue(self.access.can_write("user", view))
        self.assertTrue(self.access.can_read("a", view))
        self.assertFalse(self.access.can_write("a", view))
        self.assertFalse(self.access.can_read("b", view))
        self.assertFalse(self.access.can_read("a", replace(view, readers=())))
        self.assertFalse(self.access.can_write("user", replace(view, readers=("unknown",))))
        with self.assertRaises(ValueError):
            replace(self.reading, readers=("b",))

    def test_runtime_publication_requires_evidence(self):
        self.assertIs(self.shared.scope, Scope.DEBATE)
        self.assertTrue(self.access.can_publish("@runtime", self.shared))
        self.assertFalse(self.access.can_publish("chair", self.shared))
        self.assertTrue(self.access.can_read("b", self.shared))
        one = replace(self.shared, source_ids=("1-a",))
        self.assertFalse(self.access.can_publish("@runtime", one))
        issue = replace(one, kind=RecordKind.ISSUE)
        self.assertTrue(self.access.can_publish("@runtime", issue))
        for sources in ((), ("missing",)):
            self.assertFalse(self.access.can_publish("@runtime", replace(issue, source_ids=sources)))

    def test_topology_limits_access_to_derived_records(self):
        independent = replace(self.access, topology="independent", completed=())
        self.assertFalse(independent.can_read("a", self.reading))
        self.assertFalse(independent.can_read("a", self.shared))
        for topology in ("centralized", "hybrid"):
            hybrid = topology == "hybrid"
            messages = tuple(replace(m, recipient_ids=("chair", *m.recipient_ids)
                                     if hybrid else ("chair",)) for m in (self.a, self.b))
            access = replace(self.access, topology=topology, completed=messages, next_round=2)
            task = AssignmentMessage.from_opening(messages[1], "a", "p1", "scope")
            self.assertIn(task, access.inbox("a", (task,)))
            self.assertEqual(access.can_read("a", self.shared), hybrid)
            self.assertTrue(access.can_read("chair", self.shared))
            later = replace(access, next_round=3)
            self.assertEqual(later.can_read("a", self.reading), hybrid)
            self.assertFalse(later.can_read("chair", self.reading))
