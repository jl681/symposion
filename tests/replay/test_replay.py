import json
import subprocess
import sys
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from shutil import copytree
from unittest.mock import patch

from symposion.cli import main
from symposion.models.client import ModelClient
from symposion.paths import PACKAGE
from symposion.replay.loader import load_batches
from symposion.replay.renderer import render_html

from tests.fixtures.topology_evaluation import TopologyTestCase


def embedded_batches(html):
    return json.JSONDecoder().raw_decode(html.split("const batches=", 1)[1])[0]


class ReplayTests(TopologyTestCase):
    def test_renderer_does_not_load_analysis_or_web_server(self):
        script = """
import sys
from symposion.replay.renderer import render_html
render_html([{"title": "Offline"}])
print([m for m in sys.modules if m.startswith(("symposion.evaluation", "symposion.web"))])
"""
        imports = subprocess.check_output([sys.executable, "-BS", "-c", script], cwd=PACKAGE.parent, text=True)
        self.assertEqual(imports.strip(), "[]")

    def export(self, *args):
        path = self.out.parent / "exports" / "replay.html"
        with patch.object(ModelClient, "complete", side_effect=AssertionError("Offline only")), \
                redirect_stdout(StringIO()) as output:
            main(["ui", *args, "--output", str(path)])
        self.assertEqual(output.getvalue().strip(), path.resolve().as_uri())
        return embedded_batches(path.read_text(encoding="utf-8"))

    def test_default_selection_skips_missing_runs_and_requires_both_grade_files(self):
        dataset, judge = self.quality_fixture()
        root = self.out.parent
        copytree(self.out, root / "topology-budget-01")
        copytree(dataset, root / "budget-dataset-01")
        self.out.rename(root / "topology-01")
        dataset.rename(root / "topology-dataset-02")
        judge.rename(root / "topology-judge-02")
        budget, baseline = load_batches(root)
        self.assertEqual([budget["name"], baseline["name"]], ["topology-budget-01", "topology-01"])
        self.assertIsNone(budget["judge"])
        self.assertEqual(baseline["judge"], self.client.model)

    def test_explicit_run_only_shows_grades_when_requested(self):
        dataset, judge = self.quality_fixture()
        run = ("--run", str(self.out))
        plain, = self.export(*run)
        self.assertIsNone(plain["judge"])
        self.assertTrue(all(not r["grades"] for d in plain["debates"] for r in d["rows"] if "result" in r))

        graded, = self.export(*run, "--dataset", str(dataset), "--judge", str(judge))
        self.assertEqual(graded["judge"], self.client.model)
        for debate in graded["debates"]:
            response_score = {"independent": 0, "hybrid": 2}.get(debate["topology"], 1)
            for row in debate["rows"]:
                if "result" in row:
                    score = 1 if row["round_id"] == 1 else response_score
                    self.assertEqual(row["grades"]["groundedness"]["score"], score)

    def test_replayed_costs_are_visible_and_excluded_from_new_usage(self):
        self.build_pilot()
        self.freeze_pilot()
        with patch.object(ModelClient, "complete", side_effect=self.ablation_calls()):
            main(self.args + ["--live", "--communication-ablation"])
        batch, = self.export("--run", str(self.out))
        debates = {d["topology"]: d for d in batch["debates"]}
        self.assertEqual(set(debates), {"independent", "decentralized", "centralized", "hybrid"})
        chair, = [row for row in debates["hybrid"]["rows"] if "chair" in row]
        self.assertEqual(chair["source_metrics"]["llm_calls"], 1)
        for topology, debate in debates.items():
            self.assertEqual(debate["new_tokens"], 29 if topology == "centralized" else 12)
            for row in debate["rows"]:
                if row.get("round_id") == 1:
                    self.assertEqual(row["source_metrics"]["llm_calls"], 3)
                elif row is not chair:
                    self.assertNotIn("source_metrics", row)

    def test_invalid_selection_does_not_write_output(self):
        folder = self.out.parent
        output = folder / "invalid.html"
        with self.assertRaisesRegex(ValueError, "No recorded experiments"):
            load_batches(folder)
        for args, message in [
            (["--run", "run", "--judge", "judge"], "Use --dataset and --judge together"),
            (["--dataset", "dataset", "--judge", "judge"], "with --run"),
        ]:
            with self.subTest(args=args), redirect_stderr(StringIO()) as err, self.assertRaises(SystemExit):
                main(["ui", "--output", str(output), *args])
            self.assertIn(message, err.getvalue())
        with redirect_stderr(StringIO()) as err, self.assertRaises(SystemExit):
            main(["ui", "--run", str(self.out), "--output", str(folder / "invalid.json")])
        self.assertIn("Expected an HTML output path", err.getvalue())
        self.assertEqual(list(folder.iterdir()), [])

    def test_transcript_text_cannot_end_the_inline_script(self):
        batch = [{"title": "辩论 </script><script>alert(1)</script>"}]
        html = render_html(batch)
        self.assertNotIn("</script><script>alert", html)
        self.assertEqual(embedded_batches(html), batch)
