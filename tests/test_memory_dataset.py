import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from symposion.evaluation.memory_dataset import PILOT, load_pilot


class MemoryDatasetTests(unittest.TestCase):
    def test_pilot_controls_and_revision(self):
        pilot = load_pilot()
        probes = {p.id: p for p in pilot.probes}
        self.assertEqual(len(probes), 10)
        self.assertEqual(pilot.retrieval_targets(probes["M03"]), (1, 8))
        self.assertEqual(probes["M09"].evidence, ())
        self.assertEqual(probes["M10"].evidence, (9,))
        self.assertEqual(pilot.retrieval_targets(probes["M10"]), ())
        self.assertEqual(pilot.memories[6].speaker, "mill_agent")
        self.assertEqual(sum(bool(pilot.retrieval_targets(p)) for p in pilot.probes), 8)

    def test_reject_invalid_annotations(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "pilot.json"
            for group, key, value in (
                ("memories", "quote", "invented"),
                ("memories", "turn_id", 0),
                ("probes", "id", "M02"),
                ("probes", "evidence", [99]),
                ("probes", "evidence", []),
            ):
                with self.subTest(key=key, value=value):
                    data = json.loads(PILOT.read_text(encoding="utf-8"))
                    data[group][0][key] = value
                    path.write_text(json.dumps(data), encoding="utf-8")
                    with self.assertRaises(ValueError):
                        load_pilot(path)
