import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import Mock

from symposion.agent.session import Session
from symposion.evaluation.costs import analyze, estimate
from symposion.instrumentation import Meter, usage_totals
from symposion.knowledge.corpus import Corpus
from tests.test_chat import replies
from tests.test_llm_policy import response

USAGE = dict(prompt_tokens=100, completion_tokens=10, prompt_cache_hit_tokens=40,
             prompt_cache_miss_tokens=60)


class InstrumentationTests(unittest.TestCase):
    def test_failure_is_counted_without_fabricating_usage(self):
        client = Mock(model="mock")
        client.complete.side_effect = [{"usage": USAGE}, OSError("offline")]
        meter = Meter(client, agent_id="mill", stage="answer")
        meter.complete({})
        with self.assertRaises(OSError):
            meter.complete({})
        report = meter.report()
        self.assertEqual(report["llm_calls"], 2)
        self.assertEqual(report["request_errors"], 1)
        self.assertIsNone(report["input_tokens"])
        self.assertIsNone(estimate(report, [1, 2, 3]))

    def test_chat_separates_extraction(self):
        client = Mock(model="mock")
        corpus = Corpus()
        calls = replies(corpus.search("opinion")[0].id) + [response("record_memories", memories=[])]
        client.complete.side_effect = [dict(call, usage=USAGE) for call in calls]
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()) as log:
            Session(structured_memory=True).ask("private question", corpus, client, metrics=True)
        record = json.loads(log.getvalue())
        self.assertEqual(record["answer"]["llm_calls"], 3)
        self.assertEqual(record["extraction"]["input_tokens"], 100)
        self.assertNotIn("private question", log.getvalue())
        self.assertGreaterEqual(record["turn_ms"], 0)

    def test_legacy_and_new_usage(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "config.json").write_text(json.dumps(dict(model="mock", probes=["M01"])))
            for group in ("window", "recall", "full"):
                row = dict(group=group, probe="M01", usage=[USAGE], seconds=.5)
                if group == "window":
                    row["agent_error"] = "failed"
                else:
                    row.update(answer="ok", grade=dict(passed=True))
                if group == "recall":
                    row["judge_metrics"] = [dict(usage_totals([USAGE]), llm_ms=50)]
                (folder / f"M01-{group}.json").write_text(json.dumps(row))
            groups = analyze(folder, [1, 2, 3])["groups"]
            self.assertEqual(groups["window"]["failed_turn_usage"]["input_tokens"], 100)
            self.assertIsNone(groups["full"]["judge_usage"])
            self.assertEqual(groups["recall"]["judge_usage"]["input_tokens"], 100)
            self.assertEqual(groups["recall"]["input_tokens"], 100)
            self.assertAlmostEqual(groups["window"]["estimated_answer_cost"], .00019)
            self.assertEqual(groups["recall"]["median_turn_ms"], 500)

    def test_no_cache_breakdown_no_estimate(self):
        totals = usage_totals([dict(prompt_tokens=10, completion_tokens=1)])
        self.assertEqual(totals["input_tokens"], 10)
        self.assertIsNone(estimate(totals, [1, 2, 3]))
