import json
import unittest
from contextlib import nullcontext, redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from symposion.cli import main
from symposion.evaluation.dialogue import dataset, report
from symposion.evaluation.dialogue.metrics import measure, summarize
from symposion.evaluation.dialogue.transcript import audit_transcript
from symposion.mas.memory.ownership import MemoryAccess
from symposion.models.client import ModelClient
from tests.fixtures.model import provider
from tests.fixtures.questions import publication, revisit_opening


class DialogueMetricsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _, inputs, _ = dataset.build_dataset()
        cls.cases = {r["id"]: measure(dataset.access_from_input(r)) for r in inputs}

    def test_no_opportunity_is_unknown_even_for_a_direct_question(self):
        for key, scope in (("S01", "direct"), ("S02", "all")):
            summary = summarize([self.cases[key]])
            self.assertEqual(summary["by_audience"][scope]["last_round"], 1)
            self.assertIsNone(summary["coverage"]["answer_rate"])
            self.assertIsNone(summary["review"]["resolution_rate"])
        self.assertEqual(summarize([self.cases["S04"]])["coverage"]["answer_rate"], 0)

    def test_clarification_is_a_response_and_starts_a_separate_thread(self):
        a = publication("a", ("b",), questions=(("q1", "all"), ("q2", "user"), ("q3", None)))
        b = publication("b", ("a",), questions=(("q1", "a"),))
        defer = publication("a", ("b",), target=(b, "q1"), act="defer")
        clarify = publication("b", ("a",), target=(a, "q1"), act="clarify", questions=(("q1", "a"),))
        access = MemoryAccess("user", "example", ("a", "b"), "decentralized", 3, (b, a, clarify, defer))
        history = measure(access)
        summary = summarize([history])
        self.assertEqual(summary["coverage"]["questions"], 5)
        self.assertEqual(summary["coverage"]["opportunities"], 2)
        self.assertEqual(summary["coverage"]["response_rate"], 1)
        self.assertEqual(summary["coverage"]["responded_only"], 2)
        self.assertEqual(summary["coverage"]["answer_rate"], 0)
        for scope in ("user", "unaddressed"):
            self.assertIsNone(summary["by_audience"][scope]["response_rate"])
        self.assertEqual(summary["by_audience"]["all"]["responded"], 1)
        self.assertEqual(history["questions"][-1]["clarifies"], {"message_id": "1-a", "ref_id": "q1"})

    def test_review_requires_a_later_round_and_acceptance_can_be_revoked(self):
        for key in ("S06", "S07"):
            summary = summarize([self.cases[key]])
            self.assertEqual(summary["coverage"]["answered"], 1)
            self.assertEqual(summary["review"]["opportunities"], 0)
        reopened = summarize([self.cases["S08"]])
        review = reopened["review"]
        self.assertEqual(review["events"], {"accept_answer": 1, "object": 1})
        self.assertEqual(review["reviewed"], 1)
        self.assertEqual(review["ever_accepted"], 1)
        self.assertEqual(review["disputed_after_acceptance"], 1)
        self.assertEqual(review["acceptance_rate"], 1)
        self.assertEqual(review["resolution_rate"], 0)
        self.assertEqual(reopened["active_disagreements"], 1)
        self.assertEqual(reopened["repeated_links"], 1)
        self.assertEqual(reopened["repeated_questions"], 0)

    def test_linked_objections_retain_the_runtime_disagreement_root(self):
        a = publication("a", ("b",))
        b = publication("b", ("a",))
        first = publication("a", ("b",), target=(b, "p1"), act="object")
        other = publication("b", ("a",), target=(a, "p1"), act="agree")
        follow_up = publication("a", ("b",), target=(other, "p1"), act="agree")
        counter = publication("b", ("a",), target=(first, "p1"), act="object")
        history = measure(MemoryAccess("user", "example", ("a", "b"), "decentralized", 4,
                                       (a, b, first, other, follow_up, counter)))
        self.assertEqual(summarize([history])["persistent_disagreements"], 1)
        self.assertEqual(history["disagreements"][0]["objection_ids"], ("2-a", "3-b"))
        self.assertEqual(summarize([history])["repeated_links"], 0)

    def test_repeated_wording_keeps_both_message_local_question_ids(self):
        repeated = self.cases["S05"]
        q = repeated["questions"][-1]
        self.assertEqual(q["message_id"], "3-epicurus")
        self.assertEqual(q["repeated_from"], {"message_id": "1-epicurus", "ref_id": "q1"})
        self.assertFalse(q["opportunity"])
        self.assertEqual(q["status"], "unanswered")
        self.assertEqual(summarize([repeated])["repeated_questions"], 1)

    def test_cli_audits_each_prefix_once_and_keeps_sets_separate(self):
        with TemporaryDirectory() as tmp, patch.object(ModelClient, "configure") as configure:
            source, output = Path(tmp) / "dataset", Path(tmp) / "report"
            digest = dataset.run(source)["dataset_digest"]
            with redirect_stdout(StringIO()) as stdout:
                main(["evaluate", "dialogue-metrics", "--dataset", str(source), "--output", str(output)])
            summary = json.loads(stdout.getvalue())
            configure.assert_not_called()
            self.assertEqual(summary, json.loads((output / "summary.json").read_text()))
            self.assertEqual(summary["dataset_digest"], digest)
            self.assertIsNone(summary["execution"])
            fixed = summary["by_set"]["fixed"]
            self.assertEqual(fixed["histories"], 8)
            self.assertEqual(fixed["coverage"]["answer_rate"], 4 / 7)
            controls = summary["by_set"]["target_controls"]
            self.assertEqual(controls["histories"], 12)
            self.assertEqual(controls["coverage"]["response_rate"], 9 / 18)
            self.assertEqual(controls["coverage"]["answer_rate"], 8 / 18)
            rows = (output / "per_history.jsonl").read_text().splitlines()
            self.assertEqual(len(rows), 20)
            self.assertNotIn("preferred_acts", str(rows))
            with self.assertRaises(FileExistsError):
                report.run(dataset=source, output=output)


class DialogueTranscriptTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "exchange.jsonl"

    def exchange(self, *flags, responder=revisit_opening, fails=False):
        def metered(request):
            reply = responder(request)
            reply["usage"] = dict(prompt_tokens=12, completion_tokens=5)
            return reply

        with provider() as calls, redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            calls.side_effect = metered
            with self.assertRaises(SystemExit) if fails else nullcontext():
                main(["debate", "--live", "--no-belief-revision", *flags, "--transcript", str(self.path)])
        self.calls = calls.call_count
        return [json.loads(line) for line in self.path.read_text().splitlines()]

    def test_stage_calls_are_inclusive_and_a_return_to_q1_scores_once(self):
        rows = self.exchange()
        with redirect_stdout(StringIO()) as stdout:
            main(["evaluate", "dialogue-metrics", "--transcript", str(self.path)])
        report = json.loads(stdout.getvalue())
        summary, execution = report["dialogue"], report["execution"]
        self.assertEqual(summary["by_audience"]["direct"]["answered"], 2)
        self.assertEqual(summary["by_audience"]["direct"]["responded"], 2)
        self.assertEqual(summary["repeated_links"], 2)
        self.assertEqual(summary["by_mode"], {"dialogue": 2, "corpus": 2})
        self.assertEqual(execution["total_usage"]["llm_calls"], self.calls)
        self.assertEqual(execution["total_usage"]["tokens"], self.calls * 17)
        self.assertEqual(execution["actions"], {"search": 4, "read": 4, "answer": 6})
        self.assertEqual(execution["turn_ms"], round(sum(r["result"]["metrics"]["turn_ms"] for r in rows), 2))
        rows[2]["result"]["reading"]["reason"] = "PRIVATE_READING"
        self.assertNotIn("PRIVATE_READING", json.dumps(audit_transcript(rows)))

    def test_progress_meter_is_added_once(self):
        rows = self.exchange("--dynamic-termination", "--max-rounds", "3")
        execution = audit_transcript(rows)["execution"]
        self.assertEqual(execution["progress_usage"]["llm_calls"], 1)
        self.assertEqual(execution["total_usage"]["llm_calls"], self.calls)
        self.assertEqual(execution["total_usage"]["tokens"], self.calls * 17)

    def test_failed_round_costs_are_kept_and_both_publications_are_excluded(self):
        def fail_last(request):
            if request["tools"][0]["function"]["name"] == "select_target":
                if json.loads(request["messages"][-1]["content"])["reader_id"] == "epicurus":
                    raise OSError("PRIVATE_FAILURE")
            return revisit_opening(request)

        rows = self.exchange(responder=fail_last, fails=True)
        history = audit_transcript(rows)
        execution = history["execution"]
        self.assertEqual(history["committed_rounds"], 2)
        self.assertEqual(execution["status"], "agent_failure")
        self.assertEqual(execution["attempts"], 6)
        self.assertEqual(execution["failures"], 1)
        self.assertEqual(execution["uncommitted"], 2)
        self.assertEqual(execution["total_usage"]["llm_calls"], self.calls)
        self.assertEqual(execution["total_usage"]["request_errors"], 1)
        self.assertIsNone(execution["total_usage"]["tokens"])
        self.assertNotIn("PRIVATE_FAILURE", json.dumps(history))
        self.assertEqual(summarize([history])["coverage"]["answered"], 0)
        self.assertEqual(audit_transcript(rows[:-1])["execution"]["status"], "incomplete_round")

    def test_missing_counts_and_corrupt_transcripts(self):
        rows = self.exchange()
        metrics = rows[2]["result"]["metrics"]
        metrics.pop("rejection_count")
        metrics["correction_count"] = 1
        metrics["peer_understanding"]["llm_calls"] = 2
        execution = audit_transcript(rows)["execution"]
        self.assertIsNone(execution["decision_rejections"])
        self.assertEqual(execution["answer_corrections"], 1)
        self.assertEqual(execution["decision_retries"]["peer_understanding"], 1)
        for column, value in (("round_id", 3), ("inbox_ids", []), ("question", "Changed"),
                              ("explicit_targets", False), ("message", None)):
            bad = deepcopy(rows)
            bad[2][column] = value
            with self.subTest(column=column), self.assertRaises(ValueError):
                audit_transcript(bad)
        rows[3]["result"]["metrics"]["turn_ms"] = -1
        with self.assertRaises(ValueError):
            audit_transcript(rows)
