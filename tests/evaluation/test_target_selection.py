import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from symposion.cli import main
from symposion.evaluation.target_selection import run
from symposion.models.client import ModelClient
from tests.fixtures.responses import response


def read_request(request):
    data = json.loads(request["messages"][-1]["content"])
    ids = request["tools"][0]["function"]["parameters"]["properties"]["target_message_id"]["enum"]
    return data, ids


def pick(message_id):
    result = response("select_target", target_message_id=message_id, reason="PRIVATE_REASON")
    result["usage"] = dict(prompt_tokens=50, completion_tokens=10)
    return result


class TargetEvaluationTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.output = Path(tmp.name) / "report"
        self.client = Mock(provider="deepseek", model="fixture")

    def rows(self):
        return [json.loads(line) for line in (self.output / "per_trial.jsonl").read_text().splitlines()]

    def test_preview_balances_both_speakers_and_never_contacts_a_provider(self):
        with patch.object(ModelClient, "complete") as complete, redirect_stdout(StringIO()):
            main(["evaluate", "target-selection", "--output", str(self.output)])
            complete.assert_not_called()
        summary = json.loads((self.output / "summary.json").read_text())
        self.assertEqual((summary["probes"], summary["planned_trials"], summary["max_calls"]), (8, 16, 32))
        self.assertEqual(summary["previous_round"], {"trials": 8, "correct": 4, "selection_calls": 0})
        self.assertNotIn("selection", summary)
        rows = self.rows()
        for speaker in ("epictetus", "epicurus"):
            cases = [r for r in rows if r["reader"] == speaker and r["order"] == "chronological"]
            self.assertEqual(len(cases), 4)
            self.assertEqual(sum(r["expected"] == r["previous"] for r in cases), 2)
        with self.assertRaises(FileExistsError):
            run(self.client, self.output, live=True)
        self.client.complete.assert_not_called()

    def test_position_bias_detected_with_identical_history_and_no_label_or_reason_leak(self):
        self.client.complete.side_effect = lambda request: pick(read_request(request)[1][0])
        report = run(self.client, self.output, live=True)["selection"]
        self.assertEqual((report["correct"], report["same_choice"], report["both_correct"]), (8, 0, 0))
        self.assertEqual(len(report["order_disagreements"]), 8)
        self.assertEqual(report["usage"]["tokens"], 960)
        self.assertNotIn("PRIVATE_REASON", str((report, self.rows())))
        payloads = {}
        for row, call in zip(self.rows(), self.client.complete.call_args_list, strict=True):
            data, ids = read_request(call.args[0])
            self.assertEqual(set(data), {"question", "reader_id", "round_id", "own_latest_thesis",
                                         "own_replies", "candidates"})
            self.assertEqual([c["message_id"] for c in data["candidates"]], ids)
            self.assertEqual(ids.index(row["previous"]), int(row["order"] == "chronological"))
            self.assertEqual([c["questions"][0]["ref_id"] for c in data["candidates"]], ["q1", "q1"])
            self.assertEqual(data.pop("question"), row["question"])
            data["candidates"].sort(key=lambda c: c["round_id"])
            self.assertEqual(data, payloads.setdefault(row["history"], data))

    def test_stable_previous_round_choice_is_distinct_from_relevance(self):
        def previous(request):
            data, _ = read_request(request)
            return pick(max(data["candidates"], key=lambda c: c["round_id"])["message_id"])

        self.client.complete.side_effect = previous
        report = run(self.client, live=True)["selection"]
        self.assertEqual((report["same_choice"], report["both_correct"]), (8, 4))
        self.assertEqual((report["gained"], report["lost"]), (0, 0))
        self.assertEqual(report["by_target"], {"earlier": {"trials": 8, "correct": 0},
                                               "previous": {"trials": 8, "correct": 8}})

    def test_corrections_and_failures_count_without_treating_missing_usage_as_zero(self):
        def fail(request):
            if self.client.complete.call_count == 1:
                raise OSError("PRIVATE_ERROR")
            return pick("invalid")

        self.client.complete.side_effect = fail
        with redirect_stderr(StringIO()):
            report = run(self.client, self.output, live=True)["selection"]
        self.assertEqual(report["usage"]["llm_calls"], 31)
        self.assertEqual(report["usage"]["request_errors"], 1)
        self.assertIsNone(report["usage"]["tokens"])
        self.assertEqual((report["failures"], report["corrections"]), (16, 15))
        self.assertEqual((report["same_choice"], report["complete_pairs"]), (0, 0))
        self.assertNotIn("PRIVATE", str((report, self.rows())))
