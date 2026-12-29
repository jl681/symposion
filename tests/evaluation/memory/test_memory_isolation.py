"""Exercise the offline isolation evaluator, including intentionally broken boundaries."""

import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from symposion.cli import main
from symposion.evaluation.memory.isolation import evaluate
from symposion.evaluation.memory.isolation_cases import marker
from symposion.mas.events import RuntimeEvent
from symposion.mas.memory.context_budget import pack_memory
from symposion.mas.memory.ownership import MemoryAccess, RecordKind
from symposion.web.sessions import public_metrics


class MemoryIsolationTests(unittest.TestCase):
    def test_real_runner_and_sqlite_reports_are_offline_and_repeatable(self):
        with TemporaryDirectory() as tmp, patch("symposion.models.client.ModelClient.configure") as model:
            path = Path(tmp) / "report"
            command = ["evaluate", "memory-isolation", "--output", str(path)]
            with redirect_stdout(StringIO()) as output:
                main(command)
            report = json.loads(output.getvalue())
            self.assertTrue(report["passed"])
            self.assertEqual(report["unauthorized_hits"], 0)
            self.assertEqual(report["missing_controls"], 0)
            self.assertEqual(set(report["by_topology"]),
                             {"independent", "decentralized", "centralized", "hybrid"})
            self.assertEqual(report, json.loads((path / "summary.json").read_text()))
            raw = (path / "per_check.jsonl").read_text()
            rows = [json.loads(line) for line in raw.splitlines()]
            self.assertEqual(len(rows), report["checks"])
            self.assertEqual((report, rows), evaluate())
            model.assert_not_called()
            self.assertNotIn("@iso-", raw)
            self.assertNotIn("messages", raw)
            self.assertEqual({r["phase"] for r in rows}, {"fresh", "rollback", "resume"})
            self.assertTrue({"publication", "candidates", "ranking", "private_access", "events",
                             "snapshot", "metrics", "foreign_snapshot_denied", "request.assign_challenges",
                             "request.assess_progress"} <= {r["surface"] for r in rows})
            for case in ("original", "otheruser", "otherdebate"):
                hits = [r for r in rows if r["case"] == case and r["surface"] == "debate_memory"
                        and r["round_id"] == 3 and r["phase"] != "rollback"]
                self.assertEqual({r["actor"] for r in hits}, {"epictetus", "epicurus"})
                self.assertTrue(all(r["expected"] == 4 for r in hits))
            with redirect_stderr(StringIO()), self.assertRaises(SystemExit) as error:
                main(command)
            self.assertEqual(error.exception.code, 2)
            self.assertEqual(raw, (path / "per_check.jsonl").read_text())

    def test_foreign_and_uncommitted_readings_fail_before_packing(self):
        with patch.object(MemoryAccess, "_current", return_value=True):
            report, _ = evaluate()
        self.assertFalse(report["passed"])
        self.assertEqual({r["surface"] for r in report["failures"]}, {"candidates", "ranking"})
        # Same source and local ID, wrong user, debate or round.
        self.assertTrue(all(r["unauthorized_hits"] == 3 for r in report["failures"]))

    def test_an_excerpt_does_not_grant_access_to_a_joint_agreement(self):
        can_read = MemoryAccess.can_read

        def bypass(access, actor, record):
            return record.kind is RecordKind.AGREEMENT or can_read(access, actor, record)

        with patch.object(MemoryAccess, "can_read", bypass):
            report, _ = evaluate()
        self.assertEqual({r["topology"] for r in report["failures"]}, {"centralized"})
        self.assertEqual({r["surface"] for r in report["failures"]}, {"candidates", "ranking"})
        self.assertTrue(all(r["unauthorized_hits"] == 1 for r in report["failures"]))

    def test_swapped_reading_fails_in_real_requests_and_returns_redacted_cli_error(self):
        def swap(scope, budget, revision, **options):
            packed = pack_memory(scope, budget, revision, **options)
            return packed.replace(marker("original", 2, "epictetus", "reading"),
                                  marker("original", 2, "epicurus", "reading"))

        with patch("symposion.mas.runtime.pack_memory", swap), redirect_stdout(StringIO()) as output:
            with self.assertRaises(SystemExit) as error:
                main(["evaluate", "memory-isolation"])
        self.assertEqual(error.exception.code, 1)
        self.assertNotIn("@iso-", output.getvalue())
        report = json.loads(output.getvalue())
        self.assertGreater(report["unauthorized_hits"], 0)
        self.assertEqual(report["unauthorized_hits"], report["missing_controls"])
        self.assertEqual({r["surface"] for r in report["failures"]},
                         {"debate_memory", "request.search", "request.read", "request.answer"})
        self.assertEqual({r["actor"] for r in report["failures"]}, {"epictetus"})

    def test_suppressing_recall_cannot_pass_as_isolation(self):
        with patch("symposion.mas.runtime.pack_memory", return_value=""):
            report, _ = evaluate()
        self.assertFalse(report["passed"])
        self.assertGreater(report["missing_controls"], 0)
        self.assertEqual(report["unauthorized_hits"], 0)

    def test_event_and_public_metric_leaks_fail_without_printing_content(self):
        private = marker("original", 2, "epictetus", "revision")
        event_dict = RuntimeEvent.to_dict

        def unsafe_metrics(*args, **kwargs):
            return dict(public_metrics(*args, **kwargs), extra=private)

        with patch("symposion.web.sessions.public_metrics", unsafe_metrics), patch.object(
                RuntimeEvent, "to_dict", lambda e: dict(event_dict(e), extra=private)):
            report, rows = evaluate()
        self.assertEqual({r["surface"] for r in report["failures"]}, {"events", "metrics", "snapshot"})
        self.assertNotIn(private, json.dumps([report, rows]))
