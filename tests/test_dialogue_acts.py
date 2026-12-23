import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import asdict, replace
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock

from symposion.agent.profile import EPICTETUS_PROFILE, EPICURUS_PROFILE
from symposion.cli import main
from symposion.knowledge.corpus import Corpus
from symposion.mas.acts import DialogueAct, _decode
from symposion.mas.decentralized import run_decentralized
from symposion.mas.independent import Participant
from symposion.mas.messages import DebateMessage, build_inbox
from symposion.paths import PACKAGE
from tests.test_llm_policy import response
from tests.test_peer_understanding import summary
from tests.test_structured_exchange import structured_turn


def choose(act):
    return response("select_act", act=act, reason=f"private-{act}", goal="private goal")


class DialogueActTests(unittest.TestCase):
    def setUp(self):
        self.client = Mock(model="fixture")
        self.roster = [Participant(p, Corpus(PACKAGE / "data" / p.agent_id))
                       for p in (EPICTETUS_PROFILE, EPICURUS_PROFILE)]
        self.a, self.b = [p.corpus.search("pain")[0].id for p in self.roster]
        self.openings = structured_turn(self.a, "Opening A") + structured_turn(self.b, "Opening B")
        for stream in (redirect_stdout(StringIO()), redirect_stderr(StringIO())):
            stream.__enter__()
            self.addCleanup(stream.__exit__, None, None, None)

    def run_acts(self, turns):
        self.client.complete.side_effect = self.openings + turns
        return run_decentralized("Pain?", self.roster, self.client, structured=True,
                                 peer_understanding=True, dialogue_acts=True)

    def test_selection_drives_requests_and_only_public_act_crosses_rounds(self):
        turns = []
        acts = ["agree", "clarify", "request_evidence", "revise"]
        for i, act in enumerate(acts):
            turns += [summary(), choose(act)]
            turns += structured_turn((self.a, self.b)[i % 2], "Public reply", ("p1",))
        events = self.run_acts(turns)
        self.assertEqual(len(events), 6)
        self.assertEqual(self.client.complete.call_count, 26)
        self.assertIsNone(events[0].result.decision)
        for i, event in enumerate(events[2:]):
            self.assertEqual(event.message.kind, "response")
            self.assertEqual(event.message.act, acts[i])
            self.assertNotIn("private-", str(asdict(event.message)))
            self.assertEqual(event.result.metrics["llm_calls"], 5)
            self.assertEqual(event.result.metrics["dialogue_act"]["llm_calls"], 1)
            start = 6 + i * 5
            calls = self.client.complete.call_args_list[start:start + 5]
            selection = json.loads(calls[1].args[0]["messages"][1]["content"])
            self.assertIn("own_previous_argument", selection)
            self.assertNotIn("private-", str(selection))
            if i >= 2:
                self.assertEqual(selection["peer_act"], acts[3-i])
            for call in calls[2:]:
                system, *_, user = call.args[0]["messages"]
                self.assertIn("selected dialogue act " + acts[i], system["content"])
                self.assertNotIn("Write an objection", system["content"])
                context = json.loads(user["content"])
                self.assertEqual(context["dialogue_decision"]["act"], acts[i])
                self.assertNotIn("private-", str(context["inbox"]))

    def test_retry_and_failed_selection_stop_at_round_boundary(self):
        turns = [summary(), choose("invalid"), choose("object")]
        turns += structured_turn(self.a, "Challenge", ("p1",))
        turns += [summary(), choose("bad"), choose("bad")]
        events = self.run_acts(turns)
        self.assertEqual(len(events), 4)
        self.assertEqual(events[2].message.act, "object")
        self.assertEqual(events[2].result.metrics["dialogue_act"]["llm_calls"], 2)
        self.assertIsNone(events[3].message)
        self.assertFalse(events[3].result.metrics["dialogue_act"]["valid"])
        self.assertEqual(events[3].result.metrics["actions"], [])

    def test_allowed_acts_and_validation(self):
        for act in DialogueAct:
            self.assertEqual(_decode(choose(act.value)).act, act)
        bad = choose("agree")
        bad["choices"][0]["message"]["tool_calls"] *= 2
        for invalid in [bad, {}, choose("quit"), response("select_act", act="agree", reason="", goal="x")]:
            with self.assertRaises(ValueError):
                _decode(invalid)
        with self.assertRaises(SystemExit):
            main(["debate", "--topology", "decentralized", "--dialogue-acts"])

    def test_scripted_transcript_and_replay(self):
        with TemporaryDirectory() as d:
            path = Path(d) / "demo.jsonl"
            main(["debate", "--topology", "decentralized", "--structured-arguments",
                  "--peer-understanding", "--dialogue-acts", "--transcript", str(path)])
            rows = [json.loads(line) for line in path.read_text().splitlines()]
        log = [DebateMessage(**row["message"]) for row in rows]
        self.assertEqual([m.act for m in log], [None, None] + ["clarify"] * 4)
        for agent in ("epictetus", "epicurus"):
            self.assertEqual(len(build_inbox(agent, log, round_id=4)), 3)
        with self.assertRaises(ValueError):
            replace(log[0], act="agree")
        with self.assertRaises(ValueError):
            replace(log[2], act=None)
        with self.assertRaises(ValueError):
            build_inbox("epicurus", log[:4]+[replace(log[4], target_message_id=log[1].id)], round_id=4)
