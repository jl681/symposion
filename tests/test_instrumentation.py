import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import Mock

from symposion.agent.session import Session
from symposion.evaluation.shared.costs import estimate, totals
from symposion.instrumentation import Meter, usage_totals
from symposion.knowledge.corpus import Corpus
from tests.fixtures.responses import replies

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

    def test_chat_reports_only_answer_usage(self):
        client = Mock(model="mock")
        corpus = Corpus()
        calls = replies(corpus.search("opinion")[0].id)
        client.complete.side_effect = [dict(call, usage=USAGE) for call in calls]
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()) as log:
            Session().ask("private question", corpus, client, metrics=True)
        record = json.loads(log.getvalue())
        self.assertEqual(record["answer"]["llm_calls"], 3)
        self.assertNotIn("extraction", record)
        self.assertEqual(record["answer"]["input_tokens"], 300)
        self.assertNotIn("private question", log.getvalue())
        self.assertGreaterEqual(record["turn_ms"], 0)

    def test_aggregate_usage_counts_failed_requests_and_preserves_unknown_costs(self):
        client = Mock(model="mock")
        client.complete.side_effect = [{"usage": USAGE}, OSError("offline")]
        first = Meter(client, agent_id="epictetus", stage="opening")
        failed = Meter(client, agent_id="epicurus", stage="opening")
        first.complete({})
        with self.assertRaises(OSError):
            failed.complete({})
        rates = [1, 2, 3]
        self.assertAlmostEqual(totals([first.report()], rates)["estimated_cost"], .00019)
        report = totals([first.report(), failed.report()], rates)
        self.assertEqual(report["llm_calls"], 2)
        self.assertEqual(report["request_errors"], 1)
        self.assertIsNone(report["estimated_cost"])

    def test_no_cache_breakdown_no_estimate(self):
        counts = usage_totals([dict(prompt_tokens=10, completion_tokens=1)])
        self.assertEqual(counts["input_tokens"], 10)
        self.assertIsNone(estimate(counts, [1, 2, 3]))
