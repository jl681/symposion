import io
import json
import unittest
from contextlib import redirect_stdout
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from symposion.agent.structured_memory import MemoryCandidate
from symposion.cli import main
from symposion.evaluation.extraction import evaluate, score_turn, summarize
from symposion.evaluation.memory_dataset import load_pilot
from symposion.models.client import ModelClient


class ExtractionTests(unittest.TestCase):
    def setUp(self):
        self.pilot = load_pilot()
        self.turn = self.pilot.turns[5]
        self.ref = self.pilot.memories[5]
        self.candidate = MemoryCandidate("claim", self.turn.question, "user", "endorsed", "question")

    def score(self, *items):
        return score_turn(6, self.turn, items, self.ref)

    def test_rejected_duplicate_and_truncated_negation(self):
        item = self.candidate
        truncated = replace(item, quote=item.quote[2:])
        invalid = replace(item, quote="fabricated")
        row = self.score(item, item, invalid, truncated)
        self.assertEqual(row["status"], "exact")
        self.assertEqual(row["duplicates"], 1)
        self.assertEqual(len(row["rejected"]), 1)
        self.assertEqual(row["unmatched_candidates"], 1)
        self.assertEqual(self.score(truncated)["status"], "unmatched")

    def test_metrics_separate_missing_conflict_and_label_error(self):
        item = self.candidate
        wrong = replace(item, commitment="tentative")
        rows = [self.score(), self.score(item, wrong), self.score(wrong), self.score(item)]
        report = summarize(rows)
        self.assertEqual(report["quote_recall"], .75)
        self.assertEqual(report["exact_recall"], .25)
        self.assertEqual(report["label_accuracy"]["commitment"], .5)
        self.assertEqual(report["label_accuracy"]["subject"], 1)
        self.assertIsNone(summarize(rows[:2])["label_accuracy"]["kind"])

    def test_malformed_response_is_not_a_miss(self):
        client = Mock(model="mock")
        client.complete.return_value = {}
        with self.assertRaisesRegex(ValueError, "turn 1"):
            evaluate(self.pilot, client)

    def test_cli_reports_without_sending_labels(self):
        call = {"function": {"name": "record_memories", "arguments": {"memories": []}}}
        response = {"choices": [{"finish_reason": "tool_calls", "message": {"tool_calls": [call]}}]}
        with TemporaryDirectory() as tmp, patch.object(ModelClient, "configure") as configure, redirect_stdout(io.StringIO()):
            client = configure.return_value
            client.provider, client.model = "mock", "mock"
            client.complete.return_value = response
            out = Path(tmp) / "results"
            main(["evaluate", "extraction", "--live", "--output", str(out)])
            self.assertEqual(client.complete.call_count, 9)
            for turn, request in zip(self.pilot.turns, client.complete.call_args_list):
                payload = json.loads(request.args[0]["messages"][1]["content"])
                self.assertEqual(set(payload), {"question", "answer"})
                self.assertEqual(payload["question"], turn.question)
            self.assertEqual(json.loads((out / "summary.json").read_text())["exact_recall"], 0)
            self.assertEqual(len((out / "per_turn.jsonl").read_text().splitlines()), 9)
