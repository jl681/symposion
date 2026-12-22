import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import FrozenInstanceError, replace
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock

from symposion.agent.dialogue import build_request
from symposion.agent.philosopher import PhilosopherAgent
from symposion.agent.policy import parse_action
from symposion.agent.profile import EPICTETUS_PROFILE, EPICURUS_PROFILE, MILL_PROFILE
from symposion.agent.state import State
from symposion.agent.tool_registry import tools_for
from symposion.knowledge.corpus import Corpus
from tests.test_chat import replies
from tests.test_llm_policy import response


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
        for key in ("user", "any", "test_agent", " ", "A"):
            with self.assertRaises(ValueError):
                replace(MILL_PROFILE, agent_id=key)
        PhilosopherAgent(MILL_PROFILE, Corpus(), Mock())

    def test_wrong_and_mixed_corpora(self):
        for corpus in (Corpus(), corpus_for(EPICTETUS_PROFILE, EPICURUS_PROFILE)):
            with self.assertRaisesRegex(ValueError, "Epictetus"):
                PhilosopherAgent(EPICTETUS_PROFILE, corpus, Mock())

    def test_requests_and_recall_vocabulary(self):
        for profile in (EPICTETUS_PROFILE, EPICURUS_PROFILE):
            for agentic in (True, False):
                request = build_request(State("Why?"), "fixture", agentic=agentic,
                                        can_recall=True, profile=profile)
                self.assertIn(profile.school, request["messages"][0]["content"])
                self.assertNotIn("mill", json.dumps(request).lower())
                if agentic:
                    self.assertIn(profile.assistant_id, json.dumps(request["tools"]))
            def decode(subject):
                return parse_action(response("recall_memory", query="why", subject=subject),
                                    retrieval=True, agentic=True, registry=tools_for(profile))
            self.assertEqual(decode(profile.agent_id).subject, profile.agent_id)
            with self.assertRaises(ValueError):
                decode("mill")

    def test_shared_client_private_sessions(self):
        client = Mock(model="fixture")
        agents = [PhilosopherAgent(p, corpus_for(p), client, structured_memory=True)
                  for p in (EPICTETUS_PROFILE, EPICURUS_PROFILE)]
        self.assertIsNot(agents[0].session.registry, agents[1].session.registry)
        for agent in agents:
            client.reset_mock()
            key = agent.profile.agent_id
            item = dict(kind="claim", quote="We can err.", subject=key,
                        commitment="reported", source_field="interpretation")
            client.complete.side_effect = replies(key) + [
                response("record_memories", memories=[item, dict(item, subject="mill")])]
            with redirect_stdout(StringIO()), redirect_stderr(StringIO()) as log:
                answer = agent.ask("What is an opinion?", metrics=True)
            self.assertEqual(list(answer.citations), [key])
            metrics = json.loads(log.getvalue().splitlines()[-1])
            for stage in ("answer", "extraction"):
                self.assertEqual(metrics[stage]["agent_id"], key)
            memory, = agent.session.memories
            self.assertEqual(memory.speaker, agent.profile.assistant_id)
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
