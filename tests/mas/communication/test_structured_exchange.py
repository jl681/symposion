import json
from pathlib import Path
from tempfile import TemporaryDirectory

from tests.fixtures.model import debate as run_debate_cli
from symposion.domain.argument import Argument, ARGUMENT_SCHEMA_VERSION
from symposion.mas.communication.messages import DebateMessage, build_inbox
from symposion.mas.topology.decentralized import run_decentralized

from tests.fixtures.debates import structured_turn
from tests.fixtures.structured_exchange import StructuredExchangeTestCase


class StructuredExchangeTests(StructuredExchangeTestCase):
    def test_rendering_visibility_and_schema(self):
        turns = []
        for round_id in range(1, 4):
            for index, key in enumerate(self.keys):
                refs = () if round_id == 1 else ("i1",)
                turns.extend(structured_turn(key, f"Round {round_id} agent {index}", refs=refs))
        self.client.complete.side_effect = turns

        events = run_decentralized("Pain?", self.roster, self.client, structured=True)

        self.assertEqual(len(events), 6)
        self.assertEqual(self.client.complete.call_count, 18)
        for index, event in enumerate(events):
            message = event.message
            self.assertIsInstance(message.argument, Argument)
            self.assertEqual(message.body, message.argument.render())
            self.assertEqual(message.passage_ids, (self.keys[index % 2],))
            peer = self.roster[1 - index % 2].profile.agent_id
            expected = tuple(f"{n}-{peer}" for n in range(1, event.round_id))
            self.assertEqual(event.inbox_ids, expected)
            self.assertEqual(message.target_message_id, expected[-1] if expected else None)
            self.assertEqual(message.target_refs, () if event.round_id == 1 else ("i1",))
            self.assertEqual(event.result.metrics["actions"], ["search", "read", "answer"])
            self.assertEqual(event.result.metrics["llm_calls"], 3)
        for index, event in enumerate(events):
            self.assertTrue(event.result.metrics["first_pass_valid"])
            self.assertEqual(event.result.metrics["correction_count"], 0)
            self.assertIsNone(event.result.metrics["recovered"])
            first = index * 3
            request = self.client.complete.call_args_list[first + 2].args[0]
            answer_tool = next(t for t in request["tools"]
                               if t["function"]["name"] == "answer")
            properties = answer_tool["function"]["parameters"]["properties"]
            self.assertEqual(set(properties), {"argument", "target_refs", "endorsed_refs"})
            step = properties["argument"]["properties"]["inferences"]["items"]
            self.assertEqual(set(step["properties"]), {"premises", "conclusion", "warrant"})
            node = properties["argument"]["properties"]["nodes"]["items"]
            self.assertIs(properties["argument"]["additionalProperties"], False)
            self.assertIs(node["additionalProperties"], False)
            self.assertEqual(node["properties"]["citations"]["items"]["enum"],
                             [self.keys[index % 2]])
            self.assertEqual(node["properties"]["role"]["enum"],
                             ["thesis", "premise", "assumption", "question"])
            self.assertIn("typed argument graph", request["messages"][0]["content"])
            context = json.loads(request["messages"][-1]["content"])
            self.assertEqual(context.get("target_message_id"), event.message.target_message_id)
            self.assertNotIn(self.keys[1 - index % 2],
                             json.dumps(request["messages"][:-1]))
            self.assertNotIn(self.keys[1 - index % 2],
                             json.dumps(context["observations"]))
            if event.round_id > 1:
                target_inbox = context["inbox"][-1]
                target_argument = Argument.from_dict(target_inbox["argument"])
                for item in context["inbox"]:
                    self.assertNotIn("body", item)
                    self.assertNotIn("passage_ids", item)
                peer_message = next(e.message for e in events if e.message.id == target_inbox["id"])
                self.assertEqual(peer_message.body, target_argument.render())
                self.assertEqual(properties["target_refs"]["items"]["enum"], ["i1", "p1"])
                self.assertIn("argument", target_inbox)
                self.assertEqual(target_inbox["target_refs"],
                                 [] if event.round_id == 2 else ["i1"])
                self.assertEqual(context["target_message_id"], event.inbox_ids[-1])
                history_answer = json.loads(request["messages"][2]["content"])
                self.assertIn("argument", history_answer)
                self.assertEqual(history_answer["argument"]["nodes"][0]["id"], "t1")
            else:
                self.assertEqual(context.get("inbox"), None)
                self.assertIsNone(context.get("target_message_id"))

    def test_structured_cli_transcript_and_inbox_replay(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "structured.jsonl"
            run_debate_cli(["debate", "--topology", "decentralized", "--structured-arguments",
                  "--transcript", str(path)])
            rows = [json.loads(line) for line in path.read_text().splitlines()]
        self.assertEqual(len(rows), 6)
        self.assertEqual({row["protocol"] for row in rows}, {"structured"})
        self.assertEqual({row["argument_schema_version"] for row in rows},
                         {ARGUMENT_SCHEMA_VERSION})
        log = []
        for row in rows:
            self.assertIs(row["result"]["metrics"]["first_pass_valid"], True)
            message = DebateMessage(**row["message"])
            self.assertIsInstance(message.argument, Argument)
            self.assertEqual(message.body, message.argument.render())
            self.assertIn("argument", row["result"]["answer"])
            log.append(message)
        for row in rows:
            inbox = build_inbox(row["result"]["agent_id"], log, round_id=row["round_id"])
            self.assertEqual([m.id for m in inbox], row["inbox_ids"])
        self.assertEqual(log[2].target_message_id, "1-epicurus")
        self.assertEqual(log[3].target_message_id, "1-epictetus")
        self.assertEqual(log[2].target_refs, ("p1",))
        self.assertEqual(log[3].target_refs, ("p1",))
