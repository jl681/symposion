"""Offline tests for blind projection, evidence binding and bounded judge attempts."""

import json
from copy import deepcopy
from dataclasses import replace
from unittest.mock import patch

from symposion.cli import main
from symposion.domain.argument import Argument
from symposion.evaluation.memory import ablation, judge
from symposion.evaluation.memory.costs import analyze
from symposion.evaluation.memory.prefix import freeze
from symposion.evaluation.memory.rubric import build_job
from symposion.evaluation.shared.digest import json_digest
from symposion.evaluation.shared.judge import grade
from symposion.models.client import ModelClient
from tests.fixtures.arguments import entry
from tests.fixtures.debate_memory import DEFAULT, DebateMemoryTestCase, response, scores
from tests.fixtures.debates import structured_call


class DebateMemoryJudgeTests(DebateMemoryTestCase):
    def setUp(self):
        super().setUp()
        self.grades = self.path.parent / "grades"
        self.judge = replace(self.model, model="fixture-judge")
        self.args = ["evaluate", "debate-memory-judge", "--run", str(self.output)]

    def generate(self, cases=None):
        with patch.object(ModelClient, "complete", side_effect=self.reply):
            ablation.run(cases or self.cases[:1], self.model, self.output, live=True)
        jobs, _ = judge.schedule(self.output)
        self.rubric, self.request = next(iter(jobs.values()))
        self.good = response(scores(self.rubric))
        return jobs

    def test_same_answer_has_identical_blind_request_in_all_three_conditions(self):
        case = self.cases[0]
        private = replace(case, source="secret-source.jsonl",
                          reading=replace(case.reading, reason="secret-reading", thesis="secret-paraphrase"),
                          revision=replace(case.revision, reason="secret-revision"),
                          decision=replace(case.decision, reason="secret-choice", goal="secret-goal"))
        jobs = self.generate([private])
        self.assertEqual(len(jobs), 3)
        for (_, sample_id), (_, request) in jobs.items():
            self.assertEqual(request, self.request)
            for value in ("secret-", "memory_json", "metrics", "budget", "reading", "deepseek",
                          "iteration", "P01", "recall", "window", sample_id):
                self.assertNotIn(value, json.dumps(request))
        data = json.loads(self.request["messages"][1]["content"])
        self.assertEqual(set(data["history"]), {"own1", "own2", "peer1", "peer2"})
        self.assertEqual(data["task"]["target"], "peer2." + case.reading.focus_ref)
        self.assertEqual(data["revision"]["operation"], "retain")
        self.assertEqual(set(data["evidence"][0]), {"id", "text"})
        self.assertEqual(data["current"]["nodes"][0]["text"], "A fresh answer")

    def test_authorized_history_and_target_required_even_with_valid_graph_ids(self):
        self.generate()
        prefix = json.loads((self.output / "manifest.json").read_text())["blocks"]["P01"]["prefix"]
        raw = json.loads((self.output / "P01-1-full.json").read_text())["answer"]
        for field, bad in (("recipient_ids", ["other"]), ("round_id", 3), ("sender_id", "other")):
            forged = deepcopy(prefix)
            forged["context"]["inbox"][0][field] = bad
            with self.subTest(field=field), self.assertRaises(ValueError):
                build_job(forged, raw, "test")
        with self.assertRaises(ValueError):
            build_job(prefix, dict(raw, target_refs=["p999"]), "test")
        prefix["revision"]["before"][0]["claim"] = "Forged commitment"
        with self.assertRaisesRegex(ValueError, "public source"):
            build_job(prefix, raw, "test")

    def _question_cases(self):
        for row in self.rows:
            result, message = row["result"], row["message"]
            if row["round_id"] > 1:
                result["reading"]["focus_ref"] = result["revision"]["trigger_ref"] = "x7"
                message["target_refs"] = result["answer"]["target_refs"] = ["x7"]
                result["decision"]["act"] = message["act"] = "answer_question"
            if row["round_id"] == 3:
                row["message"] = result["answer"] = None
                continue
            graph = result["answer"]["argument"]
            question, = (n for n in graph["nodes"] if n["role"] == "question")
            recipient = message["recipient_ids"][0] if row["round_id"] == 1 else "all"
            question.update(id="x7", addressed_to=recipient)
            message.update(argument=graph, body=Argument.from_dict(graph).render())
        self.rows[-1]["result"]["decision"]["act"] = "defer"
        self.write_rows(self.rows)
        return freeze(self.path, 3, DEFAULT)

    def test_replay_and_judge_bind_each_question_to_its_original_reader(self):
        cases = self._question_cases()
        case = cases[0]
        self.assertEqual(case.context.question_peer_id, case.reading.sender_id)

        def reply(request):
            ctx = json.loads(request["messages"][-1]["content"])
            return structured_call("A fresh answer", ctx["citable_passage_ids"][0], ["x7"],
                                   include_question=False, addressed_to="")

        with patch.object(ModelClient, "complete", side_effect=reply) as model:
            report = ablation.run(cases, self.model, self.output, live=True)
        self.assertEqual(report["complete_triplets"], 2, self.err.getvalue())
        self.assertEqual(model.call_count, 6)
        jobs, _ = judge.schedule(self.output)
        self.assertEqual(len(jobs), 6)
        acts = []
        for rubric, request in jobs.values():
            self.assertEqual(rubric.criteria["engagement"].groups["peer target"], {"peer2.x7"})
            data = json.loads(request["messages"][-1]["content"])
            acts.append(data["task"]["act"])
            self.assertFalse(any(n["role"] == "question" for n in data["current"]["nodes"]))
        self.assertCountEqual(acts, ["answer_question", "defer"] * 3)
        prefix = json.loads((self.output / "manifest.json").read_text())["blocks"]["P01"]["prefix"]
        raw = json.loads((self.output / "P01-1-full.json").read_text())["answer"]
        for act in ("object", "clarify"):
            forged = dict(prefix, decision=dict(prefix["decision"], act=act))
            with self.subTest(act=act), self.assertRaises(ValueError):
                build_job(forged, raw, "test")
        forged = deepcopy(prefix)
        forged["context"]["inbox"][1]["act"] = "clarify"  # The follow-up was addressed to all.
        with self.assertRaises(ValueError):
            build_job(forged, raw, "test")
        graph = prefix["history"][0]["answer"]["argument"]
        question, = (n for n in graph["nodes"] if n["role"] == "question")
        for audience in ("user", None):
            if audience:
                question["addressed_to"] = audience
            else:
                question.pop("addressed_to")
            with self.subTest(audience=audience), self.assertRaisesRegex(ValueError, "historical peer target"):
                build_job(prefix, raw, "test")

    def test_frozen_decisions_must_match_the_focus_before_generation(self):
        row = self.rows[-1]["result"]
        for act in ("defer", "answer_question"):
            row["decision"]["act"] = act
            self.write_rows(self.rows)
            with self.subTest(act=act), self.assertRaises(ValueError):
                freeze(self.path, 3, DEFAULT)
        self._question_cases()
        row["decision"]["act"] = "agree"
        self.write_rows(self.rows)
        with self.assertRaises(ValueError):
            freeze(self.path, 3, DEFAULT)

    def test_each_dimension_requires_evidence_from_its_own_groups(self):
        self.generate()
        rubric = self.rubric
        valid = scores(rubric)
        self.assertEqual(len(rubric.validate(valid)["grades"]), 6)
        for name, bad in (("continuity", entry("peer1.p1", "current.t1")),
                          ("attribution", entry("peer1.p1", "current.t1")),
                          ("engagement", entry("current.t1")),
                          ("belief_revision", entry("own2.t1", "current.t1")),
                          ("groundedness", entry("current.q1", "passage.fake")),
                          ("memory_relevance", entry("own2.t1", "current.t1")),
                          ("continuity", dict(valid["continuity"], score=True)),
                          ("continuity", dict(valid["continuity"], reason=" "))):
            with self.subTest(name=name), self.assertRaises(ValueError):
                rubric.validate(dict(valid, **{name: bad}))

    def test_na_is_fixed_excluded_from_means_and_cannot_be_overridden(self):
        self.write_rows(self.source(False))
        self.generate(freeze(self.path, 2, DEFAULT)[:1])
        for name in ("belief_revision", "memory_relevance"):
            self.assertNotIn(name, self.rubric.criteria)
            with self.assertRaises(ValueError):
                self.rubric.validate(dict(scores(self.rubric), **{name: entry("current.t1")}))
        with patch.object(ModelClient, "complete", return_value=self.good):
            result = judge.run(self.output, self.judge, self.grades, live=True)
        dims = result["dimensions"]
        self.assertEqual(dims["belief_revision"], dict(scored=0, na=3, mean=None))
        self.assertEqual(dims["memory_relevance"], dims["belief_revision"])
        self.assertEqual(dims["continuity"], dict(scored=3, na=0, mean=1))

    def test_missing_trial_drift_and_path_substitution_abort_before_charging(self):
        self.generate()
        trial = self.output / "P01-1-recall.json"
        stored = trial.read_text()
        trial.unlink()
        with patch.object(ModelClient, "complete") as complete:
            with self.assertRaisesRegex(ValueError, "Incomplete"):
                judge.run(self.output, self.judge, self.grades, live=True)
            trial.write_text(stored.replace("A fresh answer", "edited"))
            with self.assertRaisesRegex(ValueError, "Incompatible"):
                judge.run(self.output, self.judge, self.grades, live=True)
            trial.write_text(stored)
            path = self.output / "manifest.json"
            manifest = json.loads(path.read_text())
            manifest["schedule"][0]["file"] = "../other.json"
            path.write_text(json.dumps(manifest))
            with self.assertRaisesRegex(ValueError, "manifest"):
                judge.run(self.output, self.judge, self.grades, live=True)
            del manifest["sha256"]
            path.write_text(json.dumps(dict(manifest, sha256=json_digest(manifest))))
            with self.assertRaisesRegex(ValueError, "schedule"):
                judge.run(self.output, self.judge, self.grades, live=True)
        complete.assert_not_called()

    def test_generation_failures_remain_in_denominator_without_grades(self):
        good = self.reply(ablation._request(self.cases[0], "full", self.model))
        with patch.object(ModelClient, "complete", side_effect=[OSError("offline"), good, good]):
            ablation.run(self.cases[:1], self.model, self.output, live=True)
        with patch.object(ModelClient, "complete") as complete:
            main(self.args + ["--output", str(self.grades)])
        complete.assert_not_called()
        mapping = json.loads((self.grades / "index.json").read_text())
        self.assertIsNone(mapping["P01-1-full.json"]["sample_id"])
        report = json.loads((self.grades / "summary.json").read_text())
        self.assertEqual((report["trials"], report["eligible"], report["generation_failures"]), (3, 2, 1))
        self.assertEqual(report["judge_usage"]["llm_calls"], 0)

    def test_resume_skips_valid_and_exhausted_samples_and_preserves_attempt_costs(self):
        self.generate()
        with patch.object(ModelClient, "complete", side_effect=[
                response({}), response({}), response({}), self.good, self.good]) as complete:
            first = judge.run(self.output, self.judge, self.grades, live=True, limit=1)
            self.assertEqual((first["failed"], first["pending"]), (1, 2))
            for _ in range(2):
                final = judge.run(self.output, self.judge, self.grades, live=True, resume=True)
            self.assertEqual(complete.call_count, 5)
        self.assertEqual((final["graded"], final["failed"], final["repairs"]), (2, 1, 2))
        self.assertEqual(final["judge_usage"]["input_tokens"], 500)
        self.assertEqual(final["judge_usage"]["output_tokens"], 150)
        initial, repaired = [call.args[0]["messages"] for call in complete.call_args_list[:2]]
        self.assertEqual(initial[1], repaired[1])
        self.assertIn("ONE exact ID", repaired[0]["content"])

    def test_interrupted_repair_and_corrupt_grades_do_not_trigger_new_payments(self):
        self.generate()
        with patch.object(ModelClient, "complete", side_effect=[response({}), KeyboardInterrupt()]):
            with self.assertRaises(KeyboardInterrupt):
                judge.run(self.output, self.judge, self.grades, live=True)
        with patch.object(ModelClient, "complete", return_value=self.good) as complete:
            judge.run(self.output, self.judge, self.grades, live=True, resume=True, limit=1)
            self.assertEqual(complete.call_count, 1)
            self.assertIn("ONE exact ID", complete.call_args.args[0]["messages"][0]["content"])
            with self.assertRaisesRegex(ValueError, "changed"):
                judge.run(self.output, self.model, self.grades, live=True, resume=True)
            path = self.grades / "results.json"
            rows = json.loads(path.read_text())
            rows[1]["grades"]["engagement"]["score"] = 42
            path.write_text(json.dumps(rows))
            with self.assertRaisesRegex(ValueError, "score"):
                judge.run(self.output, self.judge, self.grades, live=True, resume=True)
            self.assertEqual(complete.call_count, 1)

    def test_paired_evidence_separates_recent_and_older_sources(self):
        self.generate()
        schema = json.loads(self.request["messages"][0]["content"].split("\nJSON schema\n")[1])
        pair = schema["properties"]["memory_relevance"]["properties"]["evidence_refs"]
        self.assertEqual(pair["required"], ["current", "source"])
        self.assertEqual({v.split(".")[0] for v in pair["properties"]["source"]["enum"]}, {"own1", "peer1"})
        valid = scores(self.rubric)
        paired = deepcopy(valid)
        for item in paired.values():
            item["evidence_refs"] = dict(zip(("current", "source"), item["evidence_refs"]))
        self.assertEqual(self.rubric.validate_response(paired)["grades"], valid)
        with self.assertRaises(ValueError):
            self.rubric.validate_response(valid)
        for bad in (dict(current="current.t1", source="own2.t1"),
                    dict(current="peer1.t1", source="current.t1"),
                    dict(current="current.t1"), dict(current="current.t1", source=[])):
            paired["memory_relevance"]["evidence_refs"] = bad
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.rubric.validate_response(paired)

    def test_new_format_can_recover_only_exhausted_samples_in_a_separate_run(self):
        self.generate()
        original, index = judge.schedule(self.output, legacy=True)
        rows = []
        old = response(scores(self.rubric), legacy=True)
        with patch.object(ModelClient, "complete", side_effect=[response({}), response({}), old, old]):
            for i, job in enumerate(original.values()):
                rows.append(grade(self.judge, *job))
                if i == 0:
                    rows.append(grade(self.judge, *job, repair=True))
        first = self.grades.parent / "original"
        first.mkdir()
        (first / "config.json").write_text(json.dumps(judge._config(self.judge, original, index, True)))
        (first / "index.json").write_text(json.dumps(index))
        (first / "results.json").write_text(json.dumps(rows))
        with patch.object(ModelClient, "complete", return_value=self.good) as complete:
            report = judge.run(self.output, self.judge, first, live=True, resume=True)
            self.assertEqual(report["failed"], 1)
            preview = judge.run(self.output, self.judge, recover_from=first)
            self.assertEqual(preview["planned_samples"], 1)
            complete.assert_not_called()
            for resume in (False, True):
                report = judge.run(self.output, self.judge, self.grades, live=True,
                                   recover_from=first, resume=resume)
            self.assertEqual(complete.call_count, 1)
            self.assertEqual(report["graded"], 3)
            self.assertEqual(report["failed"], 0)
            self.assertEqual(report["judge_usage"]["llm_calls"], 5)
        attempts = json.loads((self.grades / "results.json").read_text())
        self.assertEqual(attempts[:-1], rows)
        self.assertEqual(attempts[-1]["repair"], "paired_references_v2")
        self.assertEqual(attempts[-1]["sample_id"], rows[0]["sample_id"])
        self.assertEqual(json.loads((first / "results.json").read_text()), rows)
        summary, _ = analyze(self.output, judge=self.grades)
        self.assertEqual(summary["judge"]["total"]["llm_calls"], 5)
        self.assertEqual(summary["judge"]["recovery_usage"]["llm_calls"], 1)
        self.assertEqual(summary["judge"]["formats"], {"list": 2, "paired": 1})
        self.assertEqual(sum(c["mixed_format_pairs"] for c in summary["comparisons"].values()), 2)
        attempts[0]["metrics"]["input_tokens"] += 1
        (self.grades / "results.json").write_text(json.dumps(attempts))
        with self.assertRaisesRegex(ValueError, "original judge attempts"):
            analyze(self.output, judge=self.grades)
