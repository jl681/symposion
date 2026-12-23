import json
import unittest
from contextlib import redirect_stdout
from dataclasses import asdict
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from symposion.cli import main
from symposion.evaluation.topology_rubric import RUBRIC_VERSION, rubric_for
from symposion.mas.argument import Argument
from symposion.mas.messages import CHALLENGES


def graph(question=True):
    nodes = [
        dict(id="t1", role="thesis", basis="interpretation", text="Choice matters.", citations=[]),
        dict(id="p1", role="premise", basis="textual", text="One can choose.", citations=["source_1"]),
    ]
    if question:
        nodes.append(dict(id="q1", role="question", basis="application",
                          text="What would limit choice?", citations=[]))
    return asdict(Argument.from_submission(dict(
        nodes=nodes, inferences=[dict(premises=["p1"], conclusion="t1", warrant="Choice allows action.")])))


def entry(*refs, score=1):
    return dict(score=score, reason="The inference is only partially supported.", evidence_refs=list(refs))


class TopologyRubricTests(unittest.TestCase):
    def setUp(self):
        self.sample = dict(sample_id="sample", question="Does choice matter?", argument=graph(),
                           evidence=[dict(id="source_1", text="One can choose.")])
        self.interaction = dict(self.sample, own_opening=graph())
        self.grades = dict(groundedness=entry("current.p1", "passage.source_1", score=2),
                           logical_coherence=entry("current.i1"), question_quality=entry("current.q1", score=0))

    def test_contribution_schema_and_grade_binding(self):
        rubric = rubric_for("contributions", self.sample)
        schema = rubric.grading_tool()["function"]
        self.assertTrue(schema["strict"])
        self.assertEqual(set(schema["parameters"]["required"]), self.grades.keys())
        for field in schema["parameters"]["properties"].values():
            self.assertFalse(field["additionalProperties"])
            self.assertEqual(field["properties"]["score"]["enum"], [0, 1, 2])
            self.assertEqual(set(field["required"]), {"score", "reason", "evidence_refs"})
        result = rubric.validate(self.grades)
        self.assertEqual(result, dict(view="contributions", sample_id="sample",
                                      rubric_version=RUBRIC_VERSION, grades=self.grades))

    def test_missing_question_gets_local_zero_only_on_contribution(self):
        rubric = rubric_for("contributions", dict(self.sample, argument=graph(False)))
        with self.assertRaises(ValueError):
            rubric.validate(self.grades)
        self.grades.pop("question_quality")
        fixed = rubric.validate(self.grades)["grades"]["question_quality"]
        self.assertEqual(fixed["score"], 0)
        self.assertEqual(fixed["evidence_refs"], [])
        interaction = rubric_for("interactions", dict(self.interaction, argument=graph(False)))
        self.assertFalse(interaction.fixed_scores)

    def test_invalid_scores_reasons_dimensions_and_wrong_evidence_groups(self):
        rubric = rubric_for("contributions", self.sample)
        bad = [entry("current.i1", score=s) for s in (True, 1.0, "1", -1, 3, None)]
        bad.extend([dict(entry("current.i1"), reason=" "), dict(entry("current.i1"), extra=True),
                    entry("current.t1"), entry("current.i1", "current.i1"), entry(), entry("i1")])
        for invalid in bad:
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                rubric.validate(dict(self.grades, logical_coherence=invalid))
        for grade in ({}, dict(self.grades, engagement=entry("current.p1")),
                      dict(self.grades, question_quality=entry("current.t1")),
                      dict(self.grades, groundedness=entry("current.p1", "current.t1")),
                      dict(self.grades, groundedness=entry("current.p1", "passage.unread"))):
            with self.assertRaises(ValueError):
                rubric.validate(grade)

    def test_private_critique_requires_both_current_and_opening(self):
        rubric = rubric_for("interactions", self.interaction)
        self.assertEqual(set(rubric.criteria), {"self_critique"})
        rubric.validate(dict(self_critique=entry("current.i1", "opening.i1")))
        for refs in [("current.i1", "current.t1"), ("current.i1", "peer.p1")]:
            with self.assertRaises(ValueError):
                rubric.validate(dict(self_critique=entry(*refs)))

    def test_excerpt_only_rubric_cannot_reference_unseen_peer_nodes(self):
        for challenge in CHALLENGES.values():
            sample = dict(self.interaction, challenge=challenge, source_node="p9", peer_excerpt="A selected claim.")
            rubric = rubric_for("interactions", sample)
            grades = dict(faithfulness=entry("current.p1", "peer.p9"), engagement=entry("current.i1", "peer.p9"))
            rubric.validate(grades)
            with self.assertRaises(ValueError):
                rubric.validate(dict(grades, engagement=entry("current.i1", "peer.p1")))

    def test_peer_focus_allows_inferences_and_assigned_thesis(self):
        peer = dict(self.interaction, peer_argument=graph(), target_refs=["p1", "i1"])
        rubric = rubric_for("interactions", peer)
        rubric.validate(dict(faithfulness=entry("current.p1", "peer.p1"),
                             engagement=entry("current.i1", "peer.i1")))
        assigned = dict(peer, challenge=CHALLENGES["scope"], source_node="t1", target_refs=["t1"])
        hybrid = rubric_for("interactions", assigned)
        self.assertEqual(hybrid.criteria["engagement"].groups["peer target"], {"peer.t1"})
        for bad in (dict(peer, target_refs=["t1"]), dict(peer, target_refs=[]),
                    dict(assigned, target_refs=["p1"]), dict(assigned, peer_excerpt="unexpected"),
                    dict(assigned, source_node="q1", target_refs=["q1"])):
            with self.assertRaises(ValueError):
                rubric_for("interactions", bad)

    def test_view_and_evidence_boundaries(self):
        for bad in (self.interaction, dict(self.sample, topology="independent"),
                    dict(self.sample, evidence=[]), dict(self.sample, evidence=[dict(id="other", text="Text")])):
            with self.assertRaises(ValueError):
                rubric_for("contributions", bad)
        with self.assertRaises(ValueError):
            rubric_for("interactions", self.sample)

    def test_cli_uses_only_blind_files(self):
        with TemporaryDirectory() as folder, patch("symposion.models.client.ModelClient.configure") as model:
            args = ["evaluate", "topology-rubric", "--dataset", folder]
            for view, row in (("contributions", self.sample), ("interactions", self.interaction)):
                (Path(folder) / f"{view}.jsonl").write_text(json.dumps(row) + "\n")
            with redirect_stdout(StringIO()) as output:
                main(args)
            views = json.loads(output.getvalue())["views"]
            self.assertEqual(views["interactions"]["requested"], {"self_critique": 1})
            with redirect_stdout(StringIO()) as output:
                main(args + ["--view", "contributions", "--sample-id", "sample"])
            self.assertEqual(json.loads(output.getvalue())["tool"]["function"]["name"], "grade")
            model.assert_not_called()
