"""Frozen-prefix answer comparison, independent of local transcripts and provider keys."""

import json
from dataclasses import replace
from unittest.mock import patch

from symposion.cli import main
from symposion.evaluation.memory import GROUPS
from symposion.evaluation.memory import ablation
from symposion.evaluation.memory.prefix import freeze
from symposion.evaluation.shared.digest import json_digest
from symposion.mas.memory.context_budget import ContextBudget
from symposion.models.client import ModelClient
from tests.fixtures.debate_memory import DEFAULT, DebateMemoryTestCase
from tests.fixtures.debates import structured_call


class DebateMemoryAblationTests(DebateMemoryTestCase):
    def test_cli_preview_freezes_two_speakers_and_rotates_order_without_calls(self):
        with patch.object(ModelClient, "complete") as complete:
            main(self.command + ["--repeat", "2"])
        complete.assert_not_called()
        report = json.loads((self.output / "summary.json").read_text())
        self.assertEqual((report["planned"], report["recall_changed"]), (12, 2))
        data = json.loads((self.output / "manifest.json").read_text())
        legacy = data["blocks"]["P01"]["prefix"]
        self.assertNotIn("target_message_id", legacy["context"])
        self.assertNotIn("question_peer_id", legacy["context"])
        self.assertNotIn("relaxed_graph", legacy["context"])
        self.assertNotIn("separate_revision", legacy["context"])
        self.assertNotIn("own_targets", legacy)
        self.assertNotIn("unused-secret", str(data))
        self.assertEqual([s["group"] for s in data["schedule"][::3]], ["full", "window", "recall", "full"])
        with self.assertRaises(SystemExit):
            main(self.command)

    def test_resume_preserves_the_exact_intermediate_null_address_fingerprint(self):
        ablation.run(self.cases, self.model, self.output)
        path = self.output / "manifest.json"
        saved = json.loads(path.read_text())
        for block in saved["blocks"].values():
            block["prefix"]["context"]["question_peer_id"] = None
        del saved["sha256"]
        saved["sha256"] = json_digest(saved)
        path.write_text(json.dumps(saved))
        with patch.object(ModelClient, "complete", side_effect=self.reply):
            ablation.run(self.cases, self.model, self.output, live=True, resume=True)
        manifest, rows = ablation.load_run(self.output)
        self.assertEqual(manifest, saved)
        self.assertEqual({row["manifest_sha256"] for row in rows.values()}, {saved["sha256"]})
        saved["blocks"]["P01"]["prefix"]["context"]["question_peer_id"] = "wrong"
        del saved["sha256"]
        saved["sha256"] = json_digest(saved)
        path.write_text(json.dumps(saved))
        with patch.object(ModelClient, "complete") as complete, self.assertRaisesRegex(ValueError, "changed"):
            ablation.run(self.cases, self.model, self.output, live=True, resume=True)
        complete.assert_not_called()

    def test_cross_round_prefix_and_blind_job_use_the_selected_question(self):
        from symposion.evaluation.memory.rubric import build_job
        from symposion.mas.deliberation.termination import TerminationPolicy
        from symposion.mas.persistence.transcript import exchange_row
        from symposion.mas.topology.decentralized import run_decentralized
        from tests.fixtures.questions import revisit_opening

        self.client.complete.side_effect = revisit_opening
        options = dict(structured=True, peer_understanding=True, dialogue_acts=True, explicit_targets=True,
                       belief_revision=True, termination=TerminationPolicy(4, 4))
        events = run_decentralized("Pain?", self.roster, self.client, question_addressing=True, **options)
        rows = [exchange_row(e, question="Pain?", provider="deepseek", live=False, matched_rounds=False,
                             **options) for e in events]
        self.write_rows(rows)
        case, _ = freeze(self.path, 4, DEFAULT)
        block = ablation.manifest([case], self.model, 1)["blocks"]["P01"]
        for group in ("window", "recall"):
            self.assertEqual(block["variants"][group]["inbox_ids"], ["1-epicurus", "3-epicurus"])
        prefix = json.loads(json.dumps(block["prefix"]))
        self.assertEqual(prefix["context"]["question_peer_id"], "epicurus")
        self.assertNotIn("relaxed_graph", prefix["context"])
        self.assertNotIn("separate_revision", prefix["context"])
        answer = rows[-2]["result"]["answer"]
        _, job = build_job(prefix, answer, "test")
        task = json.loads(job["messages"][-1]["content"])["task"]
        self.assertEqual(task["target"], "peer1.q1")
        prefix["own_targets"][-1] = "3-epicurus"
        with self.assertRaisesRegex(ValueError, "Invalid historical peer target"):
            build_job(prefix, answer, "test")

    def test_both_sides_of_history_change_but_target_decisions_and_evidence_do_not(self):
        for case in self.cases:
            requests = [ablation._request(case, g, self.model) for g in GROUPS]
            data = [json.loads(r["messages"][-1]["content"]) for r in requests]
            self.assertEqual([len(r["messages"]) for r in requests], [6, 4, 4])
            self.assertEqual([len(c.pop("inbox")) for c in data], [2, 1, 1])
            items = data[2].pop("debate_memory")
            self.assertTrue(items)
            self.assertTrue(all(i.get("reader", case.context.agent_id) == case.context.agent_id for i in items))
            self.assertEqual(data[0], data[1])
            self.assertEqual(data[1], data[2])
            self.assertEqual(data[0]["target_message_id"], case.reading.message_id)
            self.assertEqual(data[0]["belief_revision"]["trigger_ref"], case.reading.focus_ref)
            self.assertEqual(data[0]["observations"][0]["text"], case.evidence[0].text)
            self.assertEqual([t["function"]["name"] for t in requests[0]["tools"]], ["answer"])
            with self.assertRaises(ValueError):
                replace(case.context, controlled=True)

    def test_source_answers_later_rounds_and_outcomes_never_enter_the_prefix(self):
        for row in self.rows[4:]:
            row["result"].update(answer=None, error="future", metrics={"later": True})
            row.update(message=None, beliefs_after=None)
        self.write_rows(self.rows + [{"round_id": 4, "secret": "later"}])
        self.assertEqual(freeze(self.path, 3, DEFAULT), self.cases)
        self.rows[3]["result"]["error"] = "uncommitted"
        self.write_rows(self.rows)
        with self.assertRaisesRegex(ValueError, "did not commit"):
            freeze(self.path, 3, DEFAULT)

    def test_short_prefix_and_missing_recall_are_explicit_controls(self):
        self.write_rows(self.source(False))
        for case in freeze(self.path, 2, DEFAULT):
            self.assertIsNone(case.revision)
            variants = ablation._audit(case, self.model)
            self.assertEqual(len({v["request_sha256"] for v in variants.values()}), 1)
        for case in freeze(self.path, 3, ContextBudget(1, 1)):
            variants = ablation._audit(case, self.model)
            self.assertNotEqual(variants["full"], variants["window"])
            self.assertEqual(variants["window"], variants["recall"])

    def test_opponent_private_notes_are_not_in_the_other_speakers_inputs(self):
        self.rows[3]["result"]["reading"]["reason"] = "Opponent-only earlier reading of pain"
        self.rows[5]["result"]["decision"]["goal"] = "Opponent-only current goal"
        self.write_rows(self.rows)
        first, second = freeze(self.path, 3, DEFAULT)
        self.assertEqual(first, self.cases[0])
        self.assertIn("Opponent-only earlier", second.memory_json)
        for group in GROUPS:
            self.assertNotIn("Opponent-only", str(ablation._request(first, group, self.model)))
            self.assertIn("Opponent-only current", str(ablation._request(second, group, self.model)))

    def test_invalid_delivery_or_proposal_fails_before_generation(self):
        for field, bad in (("inbox_ids", []), ("round_id", 5), ("question", "unrelated"),
                           ("protocol", "text"), ("topology", "hybrid")):
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.write_rows(self.rows[:4] + [dict(self.rows[4], **{field: bad}), self.rows[5]])
                freeze(self.path, 3, DEFAULT)
        raw = self.rows[4]["result"]
        raw["revision"]["trigger_ref"] = "p99"
        self.write_rows(self.rows)
        with self.assertRaisesRegex(ValueError, "revision"):
            freeze(self.path, 3, DEFAULT)
        raw["reading"]["message_id"] = "1-epicurus"
        self.write_rows(self.rows)
        with self.assertRaisesRegex(ValueError, "reading"):
            freeze(self.path, 3, DEFAULT)

    def test_control_drift_aborts_all_blocks_before_calling_provider(self):
        original = ablation._request

        def drift(case, group, client):
            request = original(case, group, client)
            if case == self.cases[-1] and group == "recall":
                request["temperature"] = 1
            return request

        with patch.object(ablation, "_request", drift), patch.object(ModelClient, "complete") as complete:
            with self.assertRaisesRegex(ValueError, "outside"):
                ablation.run(self.cases, self.model, self.output, live=True)
        complete.assert_not_called()
        self.assertFalse(self.output.exists())

    def test_partial_resume_skips_recorded_answers_and_rejects_input_or_output_drift(self):
        ablation.run(self.cases, self.model, self.output)
        with patch.object(ModelClient, "complete", side_effect=[self.reply(ablation._request(
                self.cases[0], "full", self.model)), KeyboardInterrupt()]):
            with self.assertRaises(KeyboardInterrupt):
                ablation.run(self.cases, self.model, self.output, live=True, resume=True)
        with patch.object(ModelClient, "complete", side_effect=self.reply) as complete:
            with self.assertRaisesRegex(ValueError, "changed"):
                ablation.run(self.cases, replace(self.model, model="other"), self.output, live=True, resume=True)
            complete.assert_not_called()
            report = ablation.run(self.cases, self.model, self.output, live=True, resume=True)
            self.assertEqual(complete.call_count, 5)
            self.assertEqual(report["complete_triplets"], 2)
            self.assertEqual(report["groups"]["full"]["input_tokens"], 20)
            self.assertEqual(ablation.run(self.cases, self.model, self.output, live=True, resume=True), report)
            self.assertEqual(complete.call_count, 5)
            result = self.output / "P02-1-full.json"
            result.write_text(result.read_text().replace("A fresh answer", "Edited"))
            with self.assertRaisesRegex(ValueError, "Incompatible result"):
                ablation.run(self.cases, self.model, self.output, live=True, resume=True)
            self.assertEqual(complete.call_count, 5)

    def test_corrections_and_failures_stay_with_their_condition(self):
        invalid = structured_call("Wrong source", "unread_s1", ["p1"])
        invalid["usage"] = dict(prompt_tokens=5, completion_tokens=1)
        good = self.reply(ablation._request(self.cases[0], "recall", self.model))
        with patch.object(ModelClient, "complete", side_effect=[invalid, invalid, invalid, good, good]) as model:
            report = ablation.run(self.cases[:1], self.model, self.output, live=True)
            self.assertEqual(report["complete_triplets"], 0)
            self.assertEqual(report["failures"], ["P01-1-full.json"])
            self.assertEqual(report["groups"]["full"]["llm_calls"], 2)
            self.assertEqual(report["groups"]["window"]["corrections"], 1)
            self.assertEqual(report["groups"]["window"]["input_tokens"], 15)
            ablation.run(self.cases[:1], self.model, self.output, live=True, resume=True)
            self.assertEqual(model.call_count, 5)

    def test_invalid_cli_options_fail_without_output(self):
        for args in (["--round", "1"], ["--round", "4"], ["--repeat", "0"], ["--resume"],
                     ["--window-size", "0"], ["--max-memory-chars", "0"], ["--top-k", "-2"]):
            with self.subTest(args=args), self.assertRaises(SystemExit) as error:
                main(self.command + args)
            self.assertEqual(error.exception.code, 2)
        self.assertFalse(self.output.exists())
