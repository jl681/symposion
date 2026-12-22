import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from dataclasses import asdict
from pathlib import Path
from unittest.mock import Mock, patch

from symposion.cli import main
from symposion.evaluation.memory_answers import frozen_hits, generate, judge
from symposion.evaluation.memory_dataset import load_pilot
from symposion.evaluation.reports import summarize
from symposion.knowledge.corpus import Corpus, DATA
from tests.test_chat import replies
from tests.test_llm_policy import response


class MemoryAnswerTests(unittest.TestCase):
    def setUp(self):
        self.pilot = load_pilot()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.out = self.base / "out"
        (self.base / "summary.json").write_text(json.dumps(
            dict(dataset="memory_pilot", window_size=1, k=2)))
        self.rows = [dict(probe=p.id, question=p.question, group="extracted",
                          hits=[dict(memory=asdict(self.pilot.memories[i])) for i in (0, 7)])
                     for p in self.pilot.probes]
        self.save()
        self.args = ["evaluate", "memory-answers", "--directory", str(DATA),
                     "--retrieval", str(self.base), "--output", str(self.out), "--probes", "M02"]
        self.key = Corpus().search("opinion")[0].id
        output = redirect_stdout(io.StringIO())
        output.__enter__()
        self.addCleanup(output.__exit__, None, None, None)

    def save(self):
        (self.base / "per_probe.jsonl").write_text("".join(json.dumps(r) + "\n" for r in self.rows))

    def test_reject_recent_and_missing(self):
        self.rows[0]["hits"] = [dict(memory=asdict(self.pilot.memories[-1]))]
        self.save()
        with self.assertRaisesRegex(ValueError, "outside"):
            frozen_hits(self.base, self.pilot)
        self.rows.pop(0)
        self.save()
        with self.assertRaisesRegex(ValueError, "every probe"):
            frozen_hits(self.base, self.pilot)

    @patch("symposion.evaluation.memory_answers.ModelClient.configure")
    def test_context_isolation_and_blind_resume(self, configure):
        agent = Mock(model="agent")
        agent.complete.side_effect = replies(self.key) * 3
        reviewer = Mock(model="judge")
        reviewer.complete.return_value = response("grade", required_met=True,
                                                  forbidden_found=False, reason="Supported")
        configure.side_effect = [agent, agent, agent, reviewer, agent, reviewer]
        main(self.args)
        agent.complete.assert_not_called()
        self.assertFalse(self.out.exists())
        main(self.args + ["--live"])
        for index, call in enumerate(agent.complete.call_args_list):
            messages = call.args[0]["messages"]
            self.assertEqual(len(messages), 20 if index < 3 else 4)
            context = json.loads(messages[-1]["content"])
            self.assertNotIn("required", context)
            recalled = [m["turn_id"] for m in context.get("retrieved_memories", [])]
            self.assertEqual(recalled, [1, 8] if index >= 6 else [])
        for _ in range(2):
            main(self.args + ["--live", "--judge-model", "judge"])
        self.assertEqual(agent.complete.call_count, 9)
        self.assertEqual(reviewer.complete.call_count, 3)
        payload = json.loads(reviewer.complete.call_args.args[0]["messages"][1]["content"])
        self.assertEqual(set(payload), {"question", "required", "forbidden", "answer"})
        report = json.loads((self.out / "summary.json").read_text())
        self.assertEqual(report["recall"]["passed"], 1)

    def test_invalid_grade_and_forbidden_claim(self):
        client = Mock(model="judge")
        for flag in ("false", True):
            client.complete.return_value = response("grade", required_met=True,
                                                      forbidden_found=flag, reason="Contradiction")
            if flag is True:
                self.assertFalse(judge(client, self.pilot.probes[0], {})["passed"])
            else:
                with self.assertRaises(ValueError):
                    judge(client, self.pilot.probes[0], {})

    def test_agent_failure_has_no_grade(self):
        client = Mock(model="agent")
        client.complete.side_effect = replies(self.key)[:2] + [response(
            "answer", clarification="?", interpretation="x", application="y", citations=["fake"])]
        result = generate(client, Corpus(), "test", (), ())
        self.assertIn("Unread citation", result["agent_error"])
        scores = summarize([dict(group="full", **result)])["full"]
        self.assertEqual(scores["agent_errors"], 1)
        self.assertIsNone(scores["pass_rate_graded"])

    @patch("symposion.evaluation.memory_answers.ModelClient.configure")
    def test_memory_only_and_http_resume(self, configure):
        from urllib.error import HTTPError
        agent = Mock(model="agent")
        agent.complete.return_value = {"choices": [{"finish_reason": "stop",
                                                      "message": {"content": "Example"}}]}
        reviewer = Mock(model="judge")
        reviewer.complete.side_effect = HTTPError("url", 400, "Bad Request", {},
                                                  io.BytesIO(b'{"error":{"message":"invalid model"}}'))
        configure.side_effect = [agent, reviewer, agent, reviewer]
        args = self.args + ["--memory-only", "--live", "--judge-model", "judge"]
        from contextlib import redirect_stderr
        with redirect_stderr(io.StringIO()) as err, self.assertRaises(SystemExit):
            main(args)
        self.assertIn("invalid model", err.getvalue())
        self.assertTrue((self.out / "summary.json").exists())
        reviewer.complete.side_effect = None
        reviewer.complete.return_value = response("grade", required_met=True,
                                                  forbidden_found=False, reason="OK")
        main(args)
        self.assertEqual(agent.complete.call_count, 3)
        for call in agent.complete.call_args_list:
            self.assertNotIn("tools", call.args[0])
        self.assertEqual(reviewer.complete.call_count, 4)
