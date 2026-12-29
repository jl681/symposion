import json
import unittest
from dataclasses import asdict, replace
from unittest.mock import Mock

from symposion.mas.communication.messages import (
    AssignmentMessage, DebateMessage, MessageEnvelope, build_inbox, decode_message,
)
from symposion.mas.topology.centralized import chair
from tests.fixtures.arguments import valid_argument


class MessageProtocolTests(unittest.TestCase):
    def setUp(self):
        graph = valid_argument()
        self.opening = DebateMessage("1-a", 1, "a", ("chair",), "opening", graph.render(),
                                     argument=graph, passage_ids=graph.passage_ids)
        self.task = AssignmentMessage.from_opening(self.opening, "b", "p1", "scope")

    def test_common_header_and_json_round_trip(self):
        plain = DebateMessage("1-c", 1, "c", ["b"], "opening", "Claim")
        self.assertEqual(plain.payload, "Claim")
        self.assertIs(self.opening.payload, self.opening.argument)
        for message in (plain, self.opening, self.task):
            self.assertIsInstance(message, MessageEnvelope)
            self.assertEqual(decode_message(json.loads(json.dumps(asdict(message)))), message)
            for recipients in ([], ["b", "b"], [message.sender_id], "b"):
                with self.assertRaises(ValueError):
                    replace(message, recipient_ids=recipients)

    def test_assignment_preserves_origin_and_only_selected_text(self):
        self.assertEqual(self.task.sender_id, "chair")
        self.assertEqual(self.task.recipient_ids, ("b",))
        self.assertEqual(self.task.payload.source_message, self.opening.id)
        self.assertEqual(self.task.payload.excerpt, self.opening.argument.nodes[1].text)
        self.assertNotIn(self.opening.argument.nodes[0].text, str(asdict(self.task)))
        with self.assertRaises(ValueError):
            build_inbox("b", [self.task], round_id=2)

    def test_invalid_source_or_challenge(self):
        for recipient, node, challenge in (("a", "p1", "scope"), ("b", "q1", "scope"),
                                           ("b", "x1", "scope"), ("b", "p1", "vote")):
            with self.assertRaises(ValueError):
                AssignmentMessage.from_opening(self.opening, recipient, node, challenge)

    def test_unaddressed_opening_rejected_before_model_call(self):
        client = Mock()
        peer = replace(self.opening, recipient_ids=("b",))
        with self.assertRaises(ValueError):
            chair("Question", (peer,), client)
        client.complete.assert_not_called()

    def test_kind_sender_and_recipient_must_match_payload(self):
        for patch in (dict(sender_id="a"), dict(recipient_ids=["c"]), dict(kind="opening"),
                      dict(recipient_ids=["a", "b"]), dict(payload={}), dict(reason="private")):
            with self.assertRaises(ValueError):
                decode_message({**asdict(self.task), **patch})
        with self.assertRaises(ValueError):
            replace(self.opening, kind="assignment")
        with self.assertRaises(ValueError):
            replace(self.opening, sender_id="chair", recipient_ids=("a",))
