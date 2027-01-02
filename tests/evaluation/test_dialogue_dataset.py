import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import asdict, replace
from io import StringIO
from itertools import permutations
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from symposion.cli import main
from symposion.evaluation.dialogue.dataset import (
    _rows, access_from_input, build_dataset, load_dataset, run,
)
from symposion.evaluation.dialogue.scenarios import fixed_scenarios
from symposion.evaluation.target_selection import PILOT, schedule
from symposion.mas.deliberation.targets import _selection_context, target_candidates
from symposion.mas.memory.discussion import discussion_state
from symposion.mas.memory.records import ArgumentRef
from symposion.models.client import ModelClient


class DialogueDatasetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manifest, inputs, labels = build_dataset()
        cls.inputs = {row["id"]: row for row in inputs}
        cls.labels = {row["id"]: row for row in labels}

    def test_offline_command_is_reproducible_and_refuses_overwrite(self):
        with TemporaryDirectory() as tmp, patch.object(ModelClient, "configure") as configure:
            out = Path(tmp) / "first"
            other = Path(tmp) / "second"
            with redirect_stdout(StringIO()) as stream:
                main(["evaluate", "dialogue-dataset", "--output", str(out)])
                summary = json.loads(stream.getvalue())
            self.assertEqual(summary, run())
            self.assertEqual(summary, run(other))
            self.assertEqual(summary["model_calls"], 0)
            self.assertEqual(summary["generated_debates"], 0)
            with redirect_stderr(StringIO()), self.assertRaises(SystemExit):
                main(["evaluate", "dialogue-dataset", "--output", str(out)])
            configure.assert_not_called()
            for name in ("manifest.json", "inputs.jsonl", "references.jsonl"):
                self.assertEqual((out / name).read_bytes(), (other / name).read_bytes())
            manifest, rows, labels = load_dataset(out)
            self.assertEqual(manifest, self.manifest)
            self.assertEqual([r["id"] for r in rows], [r["id"] for r in labels])
            self.assertEqual(len(rows), 20)
            for row in rows:
                self.assertEqual(set(row), {"id", "question", "reader", "next_round", "messages"})
                access = access_from_input(row)
                self.assertEqual(access, access_from_input(self.inputs[row["id"]]))
                self.assertTrue(target_candidates(access, row["reader"]))

    def test_rejects_changed_plan_or_tables(self):
        with TemporaryDirectory() as tmp:
            for name in ("manifest.json", "inputs.jsonl", "references.jsonl"):
                directory = Path(tmp) / name
                run(directory)
                path = directory / name
                data = path.read_text()
                path.write_text(data.replace('"S01"', '"bad"').replace('"pending"', '"done"'))
                with self.assertRaises(ValueError):
                    load_dataset(directory)

    def test_openings_are_pending_and_each_policy_runs_once_per_block(self):
        blocks = self.manifest["opening_blocks"]
        self.assertEqual(len({b["opening_id"] for b in blocks}), 6)
        self.assertEqual(len({t["id"] for b in blocks for t in b["trials"]}), 18)
        self.assertEqual(len({b["question"] for b in blocks}), 3)
        self.assertEqual({b["status"] for b in blocks}, {"pending"})
        self.assertEqual({tuple(t["policy"] for t in b["trials"]) for b in blocks}, set(permutations("ABC")))
        for first, second in zip(blocks[::2], blocks[1::2]):
            self.assertEqual(first["question"], second["question"])
            self.assertEqual([t["policy"] for t in first["trials"]],
                             [t["policy"] for t in reversed(second["trials"])])
        self.assertEqual(self.manifest["policies"], {
            "A": {"target": "previous", "response": "cited"},
            "B": {"target": "selected", "response": "cited"},
            "C": {"target": "selected", "response": "act_aware"},
        })

    def test_eligibility_and_message_local_question_identity(self):
        def progress(key, n):
            row = self.inputs[key]
            state = discussion_state(access_from_input(row), row["reader"])
            return state.question_progress(f"{n}-epicurus", "q1")

        self.assertEqual(self.labels["S04"]["focus"], {"message_id": "1-epicurus", "ref_id": "q1"})
        self.assertEqual(self.labels["S04"]["previous"], "2-epicurus")
        self.assertEqual(progress("S04", 1)["status"], "unanswered")
        self.assertEqual(progress("S05", 1)["status"], "answered")
        self.assertEqual(progress("S05", 3)["status"], "unanswered")
        self.assertEqual(progress("S06", 1), progress("S07", 1))
        self.assertEqual(progress("S07", 1)["status"], "answered")
        self.assertIn("accept_answer", self.labels["S06"]["preferred_acts"])
        self.assertNotIn("accept_answer", self.labels["S07"]["preferred_acts"])
        self.assertEqual(progress("S08", 1)["resolution"], "disputed")
        reopened = self.inputs["S08"]
        prior = dict(reopened, next_round=4, messages=reopened["messages"][:-2])
        state = discussion_state(access_from_input(prior), prior["reader"])
        self.assertEqual(state.question_progress("1-epicurus", "q1")["resolution"], "resolved")

    def test_invalid_focus_act_history_or_visible_label_cannot_enter_replay(self):
        direct, ambiguous, unsupported, *_ = fixed_scenarios()
        for case in (replace(direct, focus=ArgumentRef("1-epictetus", "p1")),
                     replace(unsupported, focus=ArgumentRef("1-epicurus", "q1")),
                     replace(ambiguous, acts=("accept_answer",)),
                     replace(direct, messages=direct.messages[:1])):
            with self.assertRaises(ValueError):
                _rows(case)
        with self.assertRaises(ValueError):
            access_from_input(dict(self.inputs["S01"], criterion="leak"))

    def test_pilot_selector_sees_exact_original_input_in_both_orders(self):
        def context(access, row, reverse):
            reader = row["reader"]
            options = target_candidates(access, reader)
            return _selection_context(row["question"], access, reader, options[::-1] if reverse else options)

        originals = {r["probe"]: (access, r) for access, r in schedule(json.loads(PILOT.read_text()))}
        checked = set()
        for key, label in self.labels.items():
            if label.get("variant") != "pilot":
                continue
            old, source = originals[label["probe"]]
            row = self.inputs[key]
            current = access_from_input(row)
            self.assertEqual(label["focus"]["message_id"], source["expected"])
            self.assertEqual(label["previous"], source["previous"])
            for reverse in (False, True):
                self.assertEqual(context(old, source, reverse), context(current, row, reverse))
            self.assertNotIn("Fixture", str(current.completed))
            checked.add(label["probe"])
        self.assertEqual(checked, {"T04", "T05", "T08"})

    def test_recency_and_status_controls_preserve_the_relevant_content(self):
        trials = self.manifest["target_presentations"]
        self.assertEqual(len(trials), 24)
        self.assertEqual(len({t["trial_id"] for t in trials}), 24)
        for probe in ("T04", "T05", "T08"):
            keys = {r["variant"]: k for k, r in self.labels.items() if r.get("probe") == probe}
            for key in keys.values():
                self.assertCountEqual([t["order"] for t in trials if t["id"] == key],
                                      ["chronological", "reversed"])
            pilot, unanswered = (self.inputs[keys[v]] for v in ("pilot", "unanswered"))
            self.assertEqual(pilot["messages"][:2], unanswered["messages"][:2])
            self.assertEqual(pilot["messages"][-1], unanswered["messages"][-1])
            self.assertEqual(self.labels[keys["pilot"]]["question_status"],
                             "responded" if probe == "T05" else "answered")
            self.assertEqual(self.labels[keys["unanswered"]]["question_status"], "unanswered")
            early, late = (access_from_input(self.inputs[keys[v]]) for v in ("earlier", "recent"))
            self.assertEqual(early.completed[:3], late.completed[:3])
            self.assertEqual(early.completed[4], late.completed[4])
            for a, b in ((3, 5), (5, 3)):
                one, two = early.completed[a], late.completed[b]
                self.assertEqual(asdict(replace(one, id=two.id, round_id=two.round_id)), asdict(two))
            for variant, n in (("earlier", 2), ("recent", 3)):
                label = self.labels[keys[variant]]
                self.assertEqual(label["question_status"], "unanswered")
                self.assertTrue(label["focus"]["message_id"].startswith(f"{n}-"))
