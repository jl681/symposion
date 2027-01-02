import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from symposion.cli import main
from symposion.evaluation.dialogue import ablation, dataset, reliability
from symposion.mas.persistence.transcript import exchange_row
from symposion.mas.runner import corpus_path
from symposion.mas.topology.decentralized import run_decentralized
from symposion.models.client import ModelClient
from tests.fixtures.model import complete, provider
from tests.fixtures.response_failures import REVISION, scripted_response
from tests.fixtures.structured_exchange import StructuredExchangeTestCase


class ResponseFailureTests(StructuredExchangeTestCase):
    def setUp(self):
        super().setUp()
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "transcript.jsonl"

    def exchange(self, first=None, retry=None):
        self.client.complete.side_effect = scripted_response(self.keys[0], first, retry)
        options = dict(structured=True, belief_revision=True, dialogue_acts=True,
                       peer_understanding=True, explicit_targets=True)
        events = run_decentralized("Pain?", self.roster, self.client, question_addressing=True, **options)
        rows = [exchange_row(e, question="Pain?", provider="fixture", live=True,
                             matched_rounds=False, **options) for e in events]
        self.path.write_text("".join(json.dumps(row) + "\n" for row in rows))
        return events

    def test_original_and_repaired_revision_are_bound_to_the_published_claim(self):
        for fault in (None, "revision_binding", "question_address", "peer_focus", "answer_json",
                      "answer_fields", "graph_schema", "graph", "endorsement", "citation"):
            with self.subTest(fault=fault):
                events = self.exchange(fault)
                report = reliability.run(transcript=self.path)
                result = report["responses"]
                self.assertEqual(result["first_errors"], {fault: 1} if fault else {})
                self.assertEqual(result["final_errors"], {})
                self.assertEqual(result["recovered"], int(bool(fault)))
                if fault:
                    scope = events[2].result.metrics["correction_scope"]
                    self.assertEqual(result["by_correction_scope"][scope]["recovered"], 1)
                else:
                    self.assertNotIn("by_correction_scope", result)
                self.assertEqual(result["valid"], 4)
                self.assertEqual(result["committed"], 4)
                self.assertEqual(events[2].message.argument.thesis.text, REVISION)
                self.assertEqual(events[2].beliefs_after[0].claim, REVISION)
                self.assertEqual(events[2].message.target_refs, ("p1",))

    def test_failed_repair_keeps_both_errors_and_withholds_the_other_speakers_reply(self):
        for first, last in (("revision_binding", "question_address"), ("graph_schema", "answer_json"),
                            ("peer_focus", "endorsement"), ("answer_json", "graph_schema"),
                            ("citation", "citation"), ("graph", "revision_binding")):
            with self.subTest(first=first, last=last):
                events = self.exchange(first, last)
                self.assertIsNone(events[2].message)
                self.assertIsNone(events[2].beliefs_after)
                report = reliability.run(transcript=self.path)
                result = report["responses"]
                self.assertEqual(result["transitions"], [dict(first_error=first, final_error=last, count=1)])
                self.assertEqual(result["failed_after_correction"], 1)
                self.assertEqual(result["changed_error_after_correction"], int(first != last))
                scope = events[2].result.metrics["correction_scope"]
                self.assertEqual(result["by_correction_scope"][scope]["failed_after_correction"], 1)
                self.assertEqual(result["valid_uncommitted"], 1)
                self.assertEqual(result["committed"], 0)
                self.assertEqual(report["by_revision"]["with_statement"]["valid_rate"], 0)
                self.assertEqual(report["by_revision"]["without_statement"]["valid_rate"], 1)

    def test_one_draft_correction_can_reconnect_claims_and_restore_explicit_decisions(self):
        event = self.exchange("missing_endorsements", "reconnect")[2]
        self.assertEqual(event.result.metrics["correction_scope"], "draft")
        self.assertEqual(event.result.metrics["correction_count"], 1)
        self.assertEqual(event.message.target_refs, ("p1",))
        self.assertEqual(event.message.endorsed_refs, ("t1",))
        self.assertEqual(event.message.argument.inferences[0].premises, ("p1", "p2"))
        self.assertEqual(event.message.argument.thesis.text, REVISION)
        self.assertEqual(event.beliefs_after[0].claim, REVISION)
        result = reliability.run(transcript=self.path)["responses"]
        self.assertEqual(result["first_errors"], {"endorsement": 1})
        self.assertEqual(result["by_correction_scope"]["draft"]["recovered"], 1)
        self.assertEqual(result["draft_issues"]["decision_and_disconnected"], 1)
        self.assertEqual(result["committed"], 4)

    def test_joint_repair_cannot_publish_disconnected_reasoning_or_commit_a_revision(self):
        events = self.exchange("missing_endorsements", "disconnected")
        self.assertEqual(len(events), 4)
        self.assertIsNone(events[2].message)
        self.assertTrue(all(event.beliefs_after is None for event in events[2:]))
        result = reliability.run(transcript=self.path)["responses"]
        self.assertEqual(result["transitions"], [dict(first_error="endorsement", final_error="graph", count=1)])
        self.assertEqual(result["by_correction_scope"]["draft"]["failed_after_correction"], 1)
        self.assertEqual(result["draft_issues"], dict(
            affected_drafts=dict(missing_decision=1, disconnected=1),
            affected_claims=dict(missing_decision=2, disconnected=1), decision_and_disconnected=1))
        self.assertEqual(result["committed"], 0)
        self.assertEqual(result["valid_uncommitted"], 1)

    def test_audit_rejects_unknown_diagnostic_fields_and_non_counts(self):
        self.exchange("missing_endorsements")
        rows = list(map(json.loads, self.path.read_text().splitlines()))
        for invalid in ({"SECRET": 1}, {"missing_decision": False}, {"missing_decision": 0}, []):
            rows[2]["result"]["metrics"]["draft_issues"] = invalid
            self.path.write_text("".join(json.dumps(row) + "\n" for row in rows))
            with self.assertRaisesRegex(ValueError, "Invalid draft diagnostics"):
                reliability.run(transcript=self.path)

    def test_early_failures_never_count_as_failed_answer_corrections(self):
        for fault, code in (("no_read", "repeated_search"), ("peer_understanding", "peer_understanding"),
                            ("output_limit", "output_limit")):
            with self.subTest(fault=fault):
                events = self.exchange(fault)
                result = reliability.run(transcript=self.path)["responses"]
                self.assertEqual(result["turns"], 2)
                self.assertEqual(result["before_answer"], 1)
                self.assertEqual(result["answer_attempts"], 1)
                self.assertEqual(result["first_pass_rate"], 1)
                self.assertIsNone(result["recovery_rate"])
                self.assertEqual(result["final_errors"], {code: 1})
                self.assertNotIn("retrieval_recovery", result)
                if code.startswith("repeated"):
                    self.assertEqual(events[2].result.metrics["rejection_codes"], ["repeated_search", code])

    def test_closing_from_readings_preserves_revision_and_counts_answer_correction_separately(self):
        for trigger, retry in (("repeated_read", None), ("repeated_search", "repair_support")):
            with self.subTest(trigger=trigger):
                event = self.exchange(trigger, retry)[2]
                report = reliability.run(transcript=self.path)["responses"]
                self.assertEqual(event.result.metrics["actions"], ["search", "read", "answer"])
                self.assertEqual(event.result.metrics["rejection_codes"], ["repeated_search", trigger])
                self.assertEqual(event.result.metrics["retrieval_recovery"], trigger)
                self.assertEqual(event.result.metrics["llm_calls"], 8 + int(bool(retry)))
                self.assertEqual(event.message.target_refs, ("p1",))
                self.assertEqual(event.message.argument.thesis.text, REVISION)
                self.assertEqual(event.beliefs_after[0].claim, REVISION)
                self.assertEqual(report["answer_attempts"], 4)
                self.assertEqual(report["corrections"], int(bool(retry)))
                self.assertEqual(report["retrieval_recovery"],
                                 dict(attempts=1, triggers={trigger: 1}, valid=1, committed=1, declined=0,
                                      corrections=int(bool(retry)), llm_calls=1 + int(bool(retry))))

    def test_declining_from_insufficient_evidence_withholds_both_replies_and_beliefs(self):
        event = self.exchange("repeated_read", "decline")[2]
        self.assertIsNone(event.message)
        self.assertIsNone(event.beliefs_after)
        self.assertIsNone(event.result.metrics["first_pass_valid"])
        report = reliability.run(transcript=self.path)["responses"]
        self.assertEqual(report["final_errors"], {"insufficient_evidence": 1})
        self.assertEqual(report["failed_by_stage"], {"retrieval": 1})
        self.assertEqual(report["retrieval_recovery"]["declined"], 1)
        self.assertEqual(report["retrieval_recovery"]["llm_calls"], 1)
        self.assertEqual(report["valid_uncommitted"], 1)
        self.assertEqual(report["committed"], 0)
        self.assertEqual(report["corrections"], 0)

    def test_decline_option_cannot_relax_question_requirements_on_a_real_draft(self):
        event = self.exchange("repeated_search", "missing_question")[2]
        self.assertIsNone(event.message)
        self.assertEqual(event.result.metrics["correction_scope"], "questions")
        self.assertEqual(event.result.metrics["retrieval_recovery_calls"], 2)
        repair, = [c.args[0] for c in self.client.complete.call_args_list
                   if '"repair":' in c.args[0]["messages"][-1]["content"]]
        questions = repair["tools"][0]["function"]["parameters"]["properties"]["questions"]
        self.assertEqual(questions["minItems"], 1)
        self.assertNotIn("decline without publication", repair["messages"][0]["content"])
        report = reliability.run(transcript=self.path)["responses"]
        self.assertEqual(report["retrieval_recovery"]["declined"], 0)
        self.assertEqual(report["final_errors"], {"question_address": 1})

    def test_recovery_metadata_requires_matching_rejections_and_an_executed_read(self):
        self.exchange("repeated_read")
        rows = list(map(json.loads, self.path.read_text().splitlines()))
        metrics = rows[2]["result"]["metrics"]
        for change in (dict(retrieval_recovery="SECRET"), dict(retrieval_recovery="repeated_search"),
                       dict(rejection_count=1, rejection_codes=["repeated_read"]),
                       dict(actions=["search", "answer"])):
            with self.subTest(change=change), patch.dict(metrics, change):
                self.path.write_text("".join(json.dumps(row) + "\n" for row in rows))
                with self.assertRaisesRegex(ValueError, "Invalid retrieval recovery trigger"):
                    reliability.run(transcript=self.path)
        for count in (0, 2, True, None):
            with self.subTest(count=count), patch.dict(metrics, retrieval_recovery_calls=count):
                self.path.write_text("".join(json.dumps(row) + "\n" for row in rows))
                with self.assertRaisesRegex(ValueError, "Invalid retrieval recovery call count"):
                    reliability.run(transcript=self.path)

    def test_unknown_errors_do_not_leak_and_inconsistent_correction_metadata_is_rejected(self):
        self.exchange("revision_binding", "endorsement")
        rows = list(map(json.loads, self.path.read_text().splitlines()))
        bad = rows[2]["result"]
        bad["error"] = "InvalidAnswer: SECRET"
        bad["metrics"]["correction_reasons"] = ["SECRET"]
        bad["metrics"].pop("rejection_codes")
        self.path.write_text("".join(json.dumps(row) + "\n" for row in rows))
        output = self.path.parent / "diagnostics"
        result = reliability.run(transcript=self.path, output=output)
        self.assertEqual(result["responses"]["final_errors"], {"other": 1})
        self.assertEqual(result["responses"]["changed_error_after_correction"], 0)
        for name in ("summary.json", "per_attempt.jsonl"):
            saved = (output / name).read_text()
            for private in ("SECRET", "Private revision reason", REVISION, "Pain?", "private goal"):
                self.assertNotIn(private, saved)
        for field, value in (("first_pass_valid", True), ("recovered", True), ("correction_count", 0),
                             ("correction_scope", "SECRET"), ("correction_scope", ["draft"]),
                             ("correction_reasons", []), ("rejection_codes", ["SECRET"])):
            with self.subTest(field=field), patch.dict(bad["metrics"], {field: value}):
                self.path.write_text("".join(json.dumps(row) + "\n" for row in rows))
                with self.assertRaises(ValueError):
                    reliability.run(transcript=self.path)


class MatchedReliabilityTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.source = Path(tmp.name) / "dataset"
        self.folder = Path(tmp.name) / "run"
        self.output = Path(tmp.name) / "audit"
        dataset.run(self.source)
        for cm in (redirect_stdout(StringIO()), redirect_stderr(StringIO()),
                   patch.object(ablation, "corpus_path", side_effect=lambda a, live: corpus_path(a, False))):
            cm.__enter__()
            self.addCleanup(cm.__exit__, None, None, None)

    def generate(self, *, retries=0):
        with provider() as calls:
            def fail_first(request):
                if calls.call_count == 1:
                    raise OSError("private request failure")
                return complete(request)

            calls.side_effect = fail_first
            return ablation.run(self.source, self.folder, live=True, suite="debates",
                                opening_retries=retries)["debates"]

    def test_offline_cli_reads_opening_attempts_once_and_never_calls_a_model(self):
        self.generate(retries=1)
        with patch.object(ModelClient, "configure") as configure, redirect_stdout(StringIO()) as stdout:
            main(["evaluate", "dialogue-reliability", "--run", str(self.folder),
                  "--output", str(self.output)])
            configure.assert_not_called()
        report = json.loads(stdout.getvalue())
        self.assertEqual(report, json.loads((self.output / "summary.json").read_text()))
        self.assertEqual(report["debates"]["completed"], 18)
        self.assertEqual(report["openings"]["turns"], 14)
        self.assertEqual(report["openings"]["committed"], 12)
        self.assertEqual(report["openings"]["valid_uncommitted"], 1)
        self.assertEqual(report["openings"]["final_errors"], {"request_error": 1})
        self.assertEqual(report["responses"]["answer_attempts"], 72)
        self.assertEqual(report["by_policy"]["C"]["turns"], 24)
        rows = list(map(json.loads, (self.output / "per_attempt.jsonl").read_text().splitlines()))
        self.assertEqual(len(rows), 14 + 72)
        self.assertEqual(len({(r["trial_id"], r["round_id"], r["speaker"]) for r in rows}), len(rows))
        self.assertNotIn("private request failure", str(rows))
        with self.assertRaises(FileExistsError):
            reliability.run(run_dir=self.folder, output=self.output)

    def test_blocked_groups_are_excluded_and_missing_or_altered_trials_stop_the_audit(self):
        self.generate()
        report = reliability.run(run_dir=self.folder)
        self.assertEqual(report["debates"]["statuses"], {"blocked_opening": 3, "completed": 15})
        self.assertEqual(report["debates"]["completion_rate"], 1)
        self.assertEqual(report["responses"]["turns"], 60)
        self.assertIsNone(report["by_revision"]["with_statement"]["first_pass_rate"])
        trial = self.folder / "records" / "D01-2-A.json"
        bad = json.loads(trial.read_text())
        bad["result"][2]["result"]["metrics"]["first_pass_valid"] = False
        trial.write_text(json.dumps(bad))
        with self.assertRaisesRegex(ValueError, "Changed trial record"):
            reliability.run(run_dir=self.folder, output=self.output)
        trial.unlink()
        with self.assertRaises(FileNotFoundError):
            reliability.run(run_dir=self.folder, output=self.output)
        self.assertFalse(self.output.exists())
