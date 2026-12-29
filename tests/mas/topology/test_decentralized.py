import json
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock

from symposion.domain.profile import EPICTETUS_PROFILE, EPICURUS_PROFILE
from tests.fixtures.model import debate as run_debate_cli
from symposion.knowledge.corpus import Corpus
from symposion.mas.communication.messages import DebateMessage, build_inbox
from symposion.mas.runtime import Participant
from symposion.mas.topology.decentralized import run_decentralized
from symposion.paths import PACKAGE
from tests.fixtures.debates import opening
from tests.fixtures.responses import response


class ExchangeTests(unittest.TestCase):
    def setUp(self):
        self.roster = [Participant(p, Corpus(PACKAGE / "data" / p.agent_id))
                       for p in (EPICTETUS_PROFILE, EPICURUS_PROFILE)]
        self.client = Mock(model="fixture")

    def test_target_visibility_and_round_barrier(self):
        first = DebateMessage("a1", 1, "a", ("b",), "opening", "Claim")
        second = DebateMessage("b2", 2, "b", ("a",), "objection", "Why?", "a1")
        self.assertEqual(build_inbox("a", [first, second], round_id=2), ())
        self.assertEqual(build_inbox("a", [second, first], round_id=3), (second,))
        self.assertEqual(build_inbox("c", [first, second], round_id=3), ())
        leak = DebateMessage("b2", 2, "b", ("c",), "objection", "Why?", "a1")
        with self.assertRaises(ValueError):
            build_inbox("c", [first, leak], round_id=3)
        with self.assertRaises(ValueError):
            build_inbox("a", [second], round_id=3)

    def test_every_request_in_both_orders(self):
        for roster in (self.roster, self.roster[::-1]):
            self.client.reset_mock()
            keys = [p.corpus.search("pain")[0].id for p in roster]
            self.client.complete.side_effect = (opening(keys[0], 4) + opening(keys[1], 5)) * 3
            with redirect_stdout(StringIO()):
                events = run_decentralized("Pain?", roster, self.client)
            self.assertEqual(len(events), 6)
            self.assertEqual(self.client.complete.call_count, 18)
            for index, event in enumerate(events):
                peer = roster[1 - index % 2].profile.agent_id
                expected = tuple(f"{n}-{peer}" for n in range(1, event.round_id))
                self.assertEqual(event.inbox_ids, expected)
                self.assertEqual(event.message.passage_ids, (keys[index % 2],))
                self.assertEqual(event.message.target_message_id, expected[-1] if expected else None)
                self.assertEqual(event.result.metrics["llm_calls"], 3)
                for call in self.client.complete.call_args_list[index*3:index*3+3]:
                    messages = call.args[0]["messages"]
                    context = json.loads(messages[-1]["content"])
                    received = context.get("inbox", [])
                    self.assertEqual(tuple(m["id"] for m in received), expected)
                    self.assertEqual(context.get("target_message_id"), event.message.target_message_id)
                    self.assertNotIn(keys[1 - index % 2], json.dumps(messages[:-1]))
                    self.assertNotIn(keys[1 - index % 2], json.dumps(context["observations"]))

    def test_opening_repeated_read_recovers_with_empty_inbox(self):
        a = self.roster[0].corpus.search("pain")[0].id
        b, other = [hit.id for hit in self.roster[1].corpus.search("pain")]
        first, second = opening(a, 4), opening(b, 5)
        self.client.complete.side_effect = (
            first + second[:2] + [response("read", passage_id=other),
                                  response("search", query="pleasure"),
                                  second[1], second[1], second[2]]
            + (first + second) * 2)
        with redirect_stdout(StringIO()):
            events = run_decentralized("Pain?", self.roster, self.client)
        self.assertEqual(len(events), 6)
        self.assertEqual(events[1].inbox_ids, ())
        self.assertEqual(events[1].result.metrics["actions"],
                         ["search", "read", "read", "search", "answer"])
        for call in self.client.complete.call_args_list[8:10]:
            request = call.args[0]
            self.assertEqual([t["function"]["name"] for t in request["tools"]], ["answer"])
            context = json.loads(request["messages"][-1]["content"])
            self.assertEqual(context["citable_passage_ids"], sorted([b, other]))

    def test_repeated_reads_and_empty_objection_recover_before_reply(self):
        a, b = [p.corpus.search("pain")[0].id for p in self.roster]
        first, second = opening(a, 4), opening(b, 5)
        heading = response("answer", interpretation="（对开场的回应）",
                           clarification="", application="", citations=[b])
        self.client.complete.side_effect = (
            first + second + first[:2] + [first[1], first[1], first[2]]
            + second[:2] + [heading, second[2]] + first + second)
        with redirect_stdout(StringIO()):
            events = run_decentralized("Pain?", self.roster, self.client)
        self.assertEqual(len(events), 6)
        self.assertEqual(events[2].result.metrics["actions"], ["search", "read", "answer"])
        self.assertEqual(events[2].result.metrics["llm_calls"], 5)
        self.assertEqual(events[3].result.metrics["llm_calls"], 4)
        for index in (9, 10, 14):
            request = self.client.complete.call_args_list[index].args[0]
            self.assertEqual([t["function"]["name"] for t in request["tools"]], ["answer"])
            self.assertTrue(json.loads(request["messages"][-1]["content"])["inbox"])
        self.assertNotIn("（对开场的回应）", events[3].message.body)

    def test_correct_unlisted_inline_id_and_unread_objection_at_final_step(self):
        a, b = [p.corpus.search("pain")[0].id for p in self.roster]
        first, second = opening(a, 4), opening(b, 5)
        inline = response("answer", interpretation="See epicurus_princdoc_s10提到的观点",
                          clarification="Why?", application="", citations=[b])
        unread = response("answer", interpretation="Claim", clarification="Why?",
                          application="", citations=["epictetus_epicench_s9"])
        searches = [response("search", query=q) for q in ("choice", "judgment", "virtue")]
        self.client.complete.side_effect = (
            first + second[:2] + [inline, second[-1]]
            + first[:2] + searches + [unread, first[-1]] + second + first + second)
        with redirect_stdout(StringIO()):
            events = run_decentralized("Pain?", self.roster, self.client)
        self.assertEqual(len(events), 6)
        self.assertEqual(events[1].result.metrics["llm_calls"], 4)
        self.assertEqual(events[2].result.metrics["llm_calls"], 7)
        self.assertEqual(events[2].message.passage_ids, (a,))
        self.assertNotIn("epicurus_princdoc_s10", events[1].message.body)
        original, retry = [c.args[0] for c in self.client.complete.call_args_list[12:14]]
        self.assertEqual(original["messages"][1:], retry["messages"][1:])
        self.assertEqual(json.loads(retry["messages"][-1]["content"])["citable_passage_ids"], [a])
        self.assertEqual([t["function"]["name"] for t in retry["tools"]], ["answer"])

    def test_incomplete_round_stops_exchange(self):
        key = self.roster[1].corpus.search("pain")[0].id
        self.client.complete.side_effect = [OSError("offline")] + opening(key, 3)
        with redirect_stdout(StringIO()):
            events = run_decentralized("Pain?", self.roster, self.client)
        self.assertEqual(len(events), 2)
        self.assertIsNone(events[0].message)
        self.assertIsNotNone(events[1].message)

    def test_transcript_reconstructs_inboxes(self):
        with TemporaryDirectory() as folder, redirect_stdout(StringIO()):
            path = Path(folder) / "events.jsonl"
            run_debate_cli(["debate", "--no-structured-arguments", "--transcript", str(path)])
            rows = [json.loads(line) for line in path.read_text().splitlines()]
        self.assertEqual(len(rows), 6)
        self.assertEqual({row["protocol"] for row in rows}, {"text"})
        log = [DebateMessage(**row["message"]) for row in rows]
        for row in rows:
            inbox = build_inbox(row["result"]["agent_id"], log, round_id=row["round_id"])
            self.assertEqual([m.id for m in inbox], row["inbox_ids"])
