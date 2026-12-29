import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import replace
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from symposion.cli import main
from symposion.domain.profile import EPICTETUS_PROFILE, EPICURUS_PROFILE
from symposion.knowledge.corpus import Corpus
from symposion.mas.config import DEFAULT_AGENTS, QUESTION, DebateConfig
from symposion.mas.persistence.storage import DebateStore
from symposion.mas.runtime import Participant
from symposion.mas.topology.centralized import chair
from symposion.mas.topology.hybrid import run_hybrid
from symposion.mas.topology.independent import run_self_critique
from symposion.paths import PACKAGE
from tests.fixtures.debates import structured_call, structured_turn
from tests.fixtures.model import debate as run_debate_cli
from tests.fixtures.responses import response
from tests.fixtures.saved_debates import seed_debate


class HybridTests(unittest.TestCase):
    def setUp(self):
        for stream in (redirect_stdout(StringIO()), redirect_stderr(StringIO())):
            stream.__enter__()
            self.addCleanup(stream.__exit__, None, None, None)
        self.roster = [Participant(p, Corpus(PACKAGE / "data" / p.agent_id))
                       for p in (EPICTETUS_PROFILE, EPICURUS_PROFILE)]
        self.client = Mock(model="fixture")
        self.a, self.b = [p.corpus.search("pain")[0].id for p in self.roster]

    def debate(self, wrong=False):
        choice = response("assign_challenges", reason="private comparison",
                          epictetus=dict(node="t1", challenge="scope"),
                          epicurus=dict(node="p1", challenge="counterexample"))
        self.client.complete.side_effect = (
            structured_turn(self.a, "A thesis") + structured_turn(self.b, "B thesis")
            + [choice] + structured_turn(self.a, "A response", ("p1" if wrong else "t1",))
            + ([structured_call("Repaired", self.a, ("t1",))] if wrong else [])
            + structured_turn(self.b, "B response", ("p1",)))
        return run_hybrid("Pain?", self.roster, self.client)

    def test_full_graph_once_and_private_task_at_every_step(self):
        _, plan, replies = self.debate()
        self.assertEqual([r.error for r in replies], [None, None])
        self.assertEqual(plan.metrics["llm_calls"], 1)
        requests = [c.args[0] for c in self.client.complete.call_args_list]
        self.assertEqual(len(requests), 13)
        self.assertNotIn("A thesis", str(requests[3:6]))
        for i, task in enumerate(plan.assignments):
            for req in requests[7 + 3*i:10 + 3*i]:
                data = json.loads(req["messages"][-1]["content"])
                self.assertEqual(data["question"], "Pain?")
                self.assertEqual(data["target_message_id"], task.source_message)
                self.assertEqual([m["id"] for m in data["inbox"]], [task.source_message])
                self.assertIn("inferences", data["inbox"][0]["argument"])
                self.assertEqual(data["chair_assignment"]["recipient_ids"], [task.recipient])
                self.assertNotIn("excerpt", data["chair_assignment"]["payload"])
                self.assertEqual(json.dumps(data).count(task.excerpt), 1)
                self.assertNotIn("private comparison", str(req))
                self.assertNotIn("A response", str(req))
                self.assertNotIn("Write an objection", str(req))
                for tool in req["tools"]:
                    if tool["function"]["name"] == "answer":
                        refs = tool["function"]["parameters"]["properties"]["target_refs"]
                        self.assertEqual(refs["items"]["enum"], [task.source_node])

    def test_wrong_but_existing_peer_ref_requires_correction(self):
        _, _, replies = self.debate(wrong=True)
        self.assertTrue(replies[0].metrics["recovered"])
        self.assertEqual(replies[0].answer.target_refs, ("t1",))
        self.assertIn('Allowed target_refs: ["t1"]',
                      self.client.complete.call_args_list[10].args[0]["messages"][0]["content"])

    def test_forged_excerpt_blocks_both(self):
        def corrupt(*args, **kwargs):
            plan = chair(*args, **kwargs)
            a, b = plan.messages
            return replace(plan, messages=(a, replace(b, payload=replace(b.payload, excerpt="fake"))))

        with patch("symposion.mas.topology.centralized.chair", side_effect=corrupt):
            _, plan, replies = self.debate()
        self.assertIn("Routing error", plan.error)
        self.assertFalse(replies)
        self.assertEqual(self.client.complete.call_count, 7)

    def test_self_critique_has_only_own_opening(self):
        self.client.complete.side_effect = (
            structured_turn(self.a, "A thesis") + structured_turn(self.b, "B thesis")
            + structured_turn(self.a, "A revised") + structured_turn(self.b, "B revised"))
        openings, replies = run_self_critique("Pain?", self.roster, self.client)
        self.assertEqual([r.error for r in openings + replies], [None]*4)
        for i, call in enumerate(self.client.complete.call_args_list[6:]):
            messages = call.args[0]["messages"]
            self.assertIn("Critically examine", messages[0]["content"])
            self.assertIn("A thesis" if i < 3 else "B thesis", str(messages))
            self.assertNotIn("B thesis" if i < 3 else "A thesis", str(messages))
            self.assertNotIn("inbox", json.loads(messages[-1]["content"]))

    def test_self_critique_empty_refs_survive_single_step_graph_repair(self):
        turn = structured_turn(self.a, "A revised")
        fn = turn[-1]["choices"][0]["message"]["tool_calls"][0]["function"]
        graph = json.loads(fn["arguments"])["argument"]
        graph["inferences"][0]["premises"] = ["q1"]
        fn["arguments"] = json.dumps(dict(argument=graph, target_refs=[]))
        repair = response("answer", nodes=graph["nodes"], warrant="The premise supports it.", target_refs=[])
        self.client.complete.side_effect = (
            structured_turn(self.a, "A thesis") + structured_turn(self.b, "B thesis")
            + turn + [repair] + structured_turn(self.b, "B revised"))
        _, replies = run_self_critique("Pain?", self.roster, self.client)
        self.assertTrue(replies[0].metrics["recovered"])
        for call in self.client.complete.call_args_list[8:10]:
            answer = next(t["function"] for t in call.args[0]["tools"] if t["function"]["name"] == "answer")
            self.assertEqual(answer["parameters"]["properties"]["target_refs"]["maxItems"], 0)
        self.assertEqual(replies[0].answer.argument.inferences[0].premises, ("p1",))

    def test_matched_transcripts_and_reversed_roster(self):
        with TemporaryDirectory() as folder:
            db = Path(folder) / "sessions.db"
            store = DebateStore(db, "local")
            agents = ("epicurus", "epictetus")
            for topology in ("independent", "decentralized", "centralized", "hybrid"):
                path = Path(folder) / topology
                if topology == "decentralized":
                    run_debate_cli(["debate", "--matched-rounds", "--agents", *agents, "--transcript", str(path)])
                else:
                    seed_debate(store, topology, topology, agents=agents, matched_rounds=True)
                    main(["debate", "--session-db", str(db), "--resume", topology, "--transcript", str(path)])
                rows = list(map(json.loads, path.read_text().splitlines()))
                self.assertEqual({r["topology"] for r in rows}, {topology})
                self.assertTrue(all(r["matched_rounds"] for r in rows))
                self.assertEqual([r["round_id"] for r in rows if "result" in r], [1, 1, 2, 2])
                self.assertEqual(rows[0]["id"], "1-epicurus")
                if topology == "hybrid":
                    self.assertEqual(rows[-1]["inbox_ids"], ["1-chair-epictetus", "1-epicurus"])
                    self.assertEqual(rows[-1]["result"]["answer"]["target_refs"], ["t1"])

    def test_incompatible_modes(self):
        with self.assertRaisesRegex(ValueError, "Peer reading requires decentralized exchange"):
            DebateConfig.resolve(QUESTION, DEFAULT_AGENTS, "hybrid",
                                 dict(structured_arguments=True, peer_understanding=True))
        with self.assertRaises(SystemExit) as error:
            run_debate_cli(["debate", "--matched-rounds", "--dynamic-termination"])
        self.assertEqual(error.exception.code, 2)
