import json
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from symposion.cli import main
from symposion.evaluation.shared.judge import configuration, decode_grade
from symposion.evaluation.topology.judge import run, schedule
from symposion.mas.communication.messages import CHALLENGES
from symposion.models.client import ModelClient
from tests.fixtures.arguments import entry, graph


def response(grades, *, finish="stop"):
    message = dict(content=json.dumps(grades))
    return dict(choices=[dict(message=message, finish_reason=finish)],
                usage=dict(prompt_tokens=100, completion_tokens=30))


class TopologyJudgeTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.output = self.root / "grades"
        self.client = Mock(provider="deepseek", model="deepseek-v4-pro")
        self.client.prepare = ModelClient("deepseek", self.client.model, "secret").prepare
        self.sample = dict(sample_id="local-only", question="What matters?", argument=graph(False),
                           evidence=[dict(id="source_1", text="One can choose.", author="private-author",
                                          metadata="private-experiment")])
        self.interaction = dict(self.sample, own_opening=graph(), peer_excerpt="Choice matters.",
                                source_node="p9", challenge=CHALLENGES["scope"])
        self.write("contributions", self.sample)
        self.write("interactions", self.interaction)
        self.jobs = schedule(self.root)
        self.grades = dict(groundedness=entry("current.p1", "passage.source_1"),
                           logical_coherence=entry("current.i1"))
        self.peer = dict(faithfulness=entry("peer.p9", "current.t1"),
                         engagement=entry("current.p1", "peer.p9"))
        output = patch("sys.stdout", new_callable=StringIO)
        output.start()
        self.addCleanup(output.stop)

    def write(self, view, *rows):
        (self.root / f"{view}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))

    def results(self):
        return json.loads((self.output / "results.json").read_text())

    def test_cli_previews_without_private_files_network_or_output(self):
        with patch.object(ModelClient, "complete") as complete, redirect_stdout(StringIO()) as stream:
            main(["evaluate", "topology-judge", "--dataset", str(self.root), "--output", str(self.output)])
        config = json.loads(stream.getvalue())
        self.assertEqual(config["judge_model"], "deepseek-v4-pro")
        self.assertEqual((config["calls"], config["requested"], config["fixed"]), (2, 4, 1))
        self.assertFalse(self.output.exists())
        complete.assert_not_called()

    def test_only_one_view_and_sample_sent_without_local_metadata(self):
        for (view, _), (rubric, request) in self.jobs.items():
            body = self.client.prepare(request)
            self.assertEqual(body["response_format"], {"type": "json_object"})
            self.assertEqual([m["role"] for m in body["messages"]], ["system", "user"])
            system, user = [m["content"] for m in body["messages"]]
            data = json.loads(user)
            self.assertEqual(data["evidence"], [dict(id="source_1", text="One can choose.")])
            for token in ("private-", "local-only", "secret", "sample_id", "topology", "agent_id"):
                self.assertNotIn(token, json.dumps(body))
            for name in rubric.criteria:
                self.assertIn(name, system)
            if view == "contributions":
                self.assertEqual(set(data), {"argument", "question", "evidence"})
                self.assertNotIn("peer.p9", system)
            else:
                self.assertIn("peer.p9", system)
                self.assertNotIn("peer_argument", data)
                self.assertEqual(data["peer_excerpt"], "Choice matters.")

    def test_rejects_invalid_rows_before_invocation(self):
        self.write("interactions", dict(self.interaction, question="Different"))
        with self.assertRaisesRegex(ValueError, "differs"):
            schedule(self.root)
        self.write("contributions", self.sample, self.sample)
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            schedule(self.root)
        self.write("contributions", dict(self.sample, topology="hybrid"))
        with self.assertRaisesRegex(ValueError, "Unexpected context"):
            schedule(self.root)

    def test_incomplete_json_extra_choices_and_invalid_refs_fail(self):
        rubric, _ = self.jobs["contributions", "local-only"]
        duplicate = response(self.grades)
        duplicate["choices"][0]["message"]["content"] = '{"groundedness": null,' + json.dumps(self.grades)[1:]
        for malformed in (response(self.grades, finish="length"), {}, dict(choices=[]),
                          duplicate,
                          dict(choices=response(self.grades)["choices"] * 2),
                          dict(choices=[dict(finish_reason="stop", message=dict(content="{"))]),
                          response(dict(self.grades, logical_coherence=entry("current.p1")))):
            with self.subTest(malformed=malformed), self.assertRaises(ValueError):
                decode_grade(malformed, rubric)

    def test_resume_distinguishes_views_and_retains_all_attempt_costs(self):
        self.client.complete.side_effect = [response({}), response(self.peer), response(self.grades)]
        first = run(self.client, self.jobs, self.output)
        self.assertEqual((first["graded"], first["failed"], first["pending"]), (1, 1, 0))
        self.assertNotIn("grades", self.results()[0])
        for _ in range(2):
            final = run(self.client, self.jobs, self.output, resume=True)
        self.assertEqual((final["graded"], final["failed"], final["validation_errors"]), (2, 0, 1))
        self.assertEqual((final["llm_calls"], final["input_tokens"], final["output_tokens"]), (3, 300, 90))
        self.assertEqual(self.client.complete.call_count, 3)
        rows = self.results()
        self.assertEqual(rows[-1]["repair"], "reference_groups_v1")
        original, _, repair = [call.args[0]["messages"] for call in self.client.complete.call_args_list]
        self.assertEqual(original[1], repair[1])
        self.assertIn("current claim", repair[0]["content"])
        self.assertNotIn("peer.p9", repair[0]["content"])
        self.assertNotIn("local-only", repair[0]["content"])
        self.assertNotIn("ONE exact ID", original[0]["content"])
        self.assertIn("ONE exact ID", repair[0]["content"])
        self.assertEqual(rows[-1]["grades"]["question_quality"]["score"], 0)
        self.assertEqual(rows[1]["grades"], self.peer)
        self.assertNotIn("secret", (self.output / "config.json").read_text())
        rows[-1]["grades"]["question_quality"]["score"] = 1
        (self.output / "results.json").write_text(json.dumps(rows))
        with self.assertRaisesRegex(ValueError, "fixed scores"):
            run(self.client, self.jobs, self.output, resume=True)

    def test_network_error_stops_before_next_batch_and_unknown_usage_stays_unknown(self):
        self.client.complete.side_effect = [OSError("timeout"), response(self.grades), response(self.peer)]
        with self.assertRaisesRegex(ValueError, "request failed"):
            run(self.client, self.jobs, self.output)
        self.assertEqual(self.client.complete.call_count, 1)
        self.assertEqual(self.results()[0]["error_type"], "request")
        limited = run(self.client, self.jobs, self.output, resume=True, limit=1)
        self.assertEqual((limited["graded"], limited["pending"]), (1, 1))
        final = run(self.client, self.jobs, self.output, resume=True)
        self.assertEqual(final["request_errors"], 1)
        self.assertIsNone(final["input_tokens"])
        self.assertEqual(final["reported_usage"]["input_tokens"], 200)

    def test_concurrent_results_are_bound_to_correct_view(self):
        def complete(request):
            data = json.loads(request["messages"][1]["content"])
            return response(self.peer if "own_opening" in data else self.grades)

        self.client.complete.side_effect = complete
        report = run(self.client, self.jobs, self.output, workers=2)
        self.assertEqual(report["graded"], 2)
        self.assertEqual({r["view"] for r in self.results()}, {"contributions", "interactions"})
        run(self.client, self.jobs, self.output, resume=True)
        self.assertEqual(self.client.complete.call_count, 2)

    def test_network_failure_preserves_other_inflight_grades(self):
        def complete(request):
            if "own_opening" in json.loads(request["messages"][1]["content"]):
                raise OSError("timeout")
            return response(self.grades)

        self.client.complete.side_effect = complete
        with self.assertRaisesRegex(ValueError, "request failed"):
            run(self.client, self.jobs, self.output, workers=2)
        self.assertEqual(len(self.results()), 2)
        self.client.complete.side_effect = [response(self.peer)]
        report = run(self.client, self.jobs, self.output, resume=True)
        self.assertEqual((report["llm_calls"], report["graded"]), (3, 2))

    def test_resume_refuses_changed_model_or_request_and_new_run_refuses_overwrite(self):
        self.client.complete.return_value = response(self.grades)
        run(self.client, self.jobs, self.output, limit=1)
        with self.assertRaisesRegex(ValueError, "empty output"):
            run(self.client, self.jobs, self.output)
        self.client.model = "other"
        with self.assertRaisesRegex(ValueError, "changed"):
            run(self.client, self.jobs, self.output, resume=True)
        self.client.model = "deepseek-v4-pro"
        before = configuration(self.client, self.jobs)
        self.jobs["interactions", "local-only"][1]["messages"][0]["content"] += "Changed"
        self.assertNotEqual(before, configuration(self.client, self.jobs))
        with self.assertRaisesRegex(ValueError, "changed"):
            run(self.client, self.jobs, self.output, resume=True)
        self.assertEqual(self.client.complete.call_count, 1)
