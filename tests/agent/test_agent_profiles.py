import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import FrozenInstanceError, replace
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock

from symposion.agent.philosopher import PhilosopherAgent
from symposion.agent.policy import parse_action
from symposion.agent.state import State
from symposion.agent.turn_request import build_request
from symposion.domain.profile import EPICTETUS_PROFILE, EPICURUS_PROFILE, MILL_PROFILE
from symposion.knowledge.corpus import Corpus
from tests.fixtures.responses import replies, response


def corpus_for(*profiles):
    with TemporaryDirectory() as folder:
        rows = [dict(id=p.agent_id, author=p.name, title="Fixture", chapter="I", paragraph=1,
                     text=f"An opinion in {p.name}'s fixture.", source_url="https://example.org")
                for p in profiles]
        (Path(folder) / "sample.jsonl").write_text("\n".join(map(json.dumps, rows)))
        return Corpus(Path(folder))


class ProfileTests(unittest.TestCase):
    def test_identity(self):
        with self.assertRaises(FrozenInstanceError):
            MILL_PROFILE.name = "Changed"
        for key in ("user", "all", "any", "test_agent", " ", "A"):
            with self.assertRaises(ValueError):
                replace(MILL_PROFILE, agent_id=key)
        PhilosopherAgent(MILL_PROFILE, Corpus(), Mock())

    def test_wrong_and_mixed_corpora(self):
        for corpus in (Corpus(), corpus_for(EPICTETUS_PROFILE, EPICURUS_PROFILE)):
            with self.assertRaisesRegex(ValueError, "Epictetus"):
                PhilosopherAgent(EPICTETUS_PROFILE, corpus, Mock())

    def test_corpus_only_tools_and_prompts(self):
        for profile in (EPICTETUS_PROFILE, EPICURUS_PROFILE):
            for agentic in (True, False):
                request = build_request(State("Why?"), "fixture", agentic=agentic, profile=profile)
                self.assertIn(profile.school, request["messages"][0]["content"])
                self.assertNotIn("mill", json.dumps(request).lower())
                self.assertEqual([t["function"]["name"] for t in request["tools"]], ["search"])
                for key in ("recall_memory", "answer_from_memory", "retrieved_memories", "recall_intent"):
                    self.assertNotIn(key, json.dumps(request))
            for name in ("recall_memory", "answer_from_memory"):
                with self.subTest(tool=name), self.assertRaisesRegex(ValueError, "Unsupported tool"):
                    parse_action(response(name, query="why"), retrieval=True, agentic=True)

    def test_shared_client_private_sessions(self):
        client = Mock(model="fixture")
        agents = [PhilosopherAgent(p, corpus_for(p), client)
                  for p in (EPICTETUS_PROFILE, EPICURUS_PROFILE)]
        self.assertIsNot(agents[0].session.registry, agents[1].session.registry)
        for agent in agents:
            client.reset_mock()
            key = agent.profile.agent_id
            client.complete.side_effect = replies(key)
            with redirect_stdout(StringIO()), redirect_stderr(StringIO()) as log:
                answer = agent.ask("What is an opinion?", metrics=True)
            self.assertEqual(list(answer.citations), [key])
            metrics = json.loads(log.getvalue().splitlines()[-1])
            self.assertEqual(metrics["answer"]["agent_id"], key)
            self.assertEqual(client.complete.call_count, 3)
            self.assertNotIn("extraction", metrics)
            self.assertNotIn("recall_hits", metrics)
            for call in client.complete.call_args_list:
                request = json.dumps(call.args[0]).lower()
                self.assertNotIn("mill", request)
                self.assertIn(key, request)
                self.assertNotIn("epictetus" if key == "epicurus" else "epicurus", request)
        self.assertEqual([len(a.session.turns) for a in agents], [1, 1])

    def test_foreign_citation_does_not_commit_turn(self):
        client = Mock(model="fixture")
        agent = PhilosopherAgent(EPICTETUS_PROFILE, corpus_for(EPICTETUS_PROFILE), client)
        client.complete.side_effect = replies("epictetus")[:2] + replies("epicurus")[2:]
        with redirect_stdout(StringIO()), self.assertRaisesRegex(ValueError, "Unread citation"):
            agent.ask("What is an opinion?")
        self.assertEqual(agent.session.turns, [])

    def test_prepare_uses_only_the_committed_window_and_commit_needs_no_model(self):
        client = Mock(model="fixture")
        agent = PhilosopherAgent(EPICTETUS_PROFILE, corpus_for(EPICTETUS_PROFILE),
                                 client, window_size=1)
        client.complete.side_effect = replies("epictetus") * 3
        with redirect_stdout(StringIO()):
            agent.ask("First opinion?")
            agent.ask("Second opinion?")
            candidate = agent.session.prepare_turn("Third opinion?", agent.corpus, client)
        for call in client.complete.call_args_list[-3:]:
            messages = call.args[0]["messages"]
            self.assertEqual([m["role"] for m in messages], ["system", "user", "assistant", "user"])
            self.assertEqual(messages[1]["content"], "Second opinion?")
            self.assertNotIn("First opinion?", str(messages))
        self.assertEqual(len(agent.session.turns), 2)
        self.assertIs(agent.session.commit_turn(candidate), candidate.answer)
        self.assertEqual(agent.session.turns[-1], candidate)
        self.assertEqual(client.complete.call_count, 9)
        agent.session.reset()
        self.assertEqual(agent.session.turns, [])
