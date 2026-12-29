import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from symposion.cli import main
from symposion.evaluation.shared.judge import configuration
from symposion.evaluation.topology.dataset import build_dataset
from symposion.evaluation.topology.judge import schedule
from symposion.evaluation.topology.pilot import TOPOLOGIES
from symposion.knowledge.corpus import Corpus
from symposion.models.client import ModelClient
from symposion.paths import PACKAGE

from tests.fixtures.debates import structured_turn
from tests.fixtures.responses import response


class TopologyTestCase(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.out = Path(folder.name) / "run"
        self.root = PACKAGE / "data"
        self.args = ["evaluate", "topology", "--directory", str(self.root), "--output", str(self.out)]
        for stream in (redirect_stdout(StringIO()), redirect_stderr(StringIO())):
            stream.__enter__()
            self.addCleanup(stream.__exit__, None, None, None)
        self.keys = [Corpus(self.root / name).search("pain")[0].id for name in ("epictetus", "epicurus")]
        self.client = ModelClient("deepseek", "fixture", "never-persist-this")
        configure = patch.object(ModelClient, "configure", return_value=self.client)
        configure.start()
        self.addCleanup(configure.stop)

    def calls(self, topology):
        a, b = self.keys
        calls = structured_turn(a, "A opening") + structured_turn(b, "B opening")
        if topology in ("centralized", "hybrid"):
            choice = response("assign_challenges", reason="scope",
                              epictetus=dict(node="p1", challenge="scope"),
                              epicurus=dict(node="p1", challenge="evidence"))
            choice["usage"] = dict(prompt_tokens=12, completion_tokens=5)
            calls.append(choice)
        refs = ("p1",) if topology in ("decentralized", "hybrid") else ()
        return calls + structured_turn(a, "A response", refs) + structured_turn(b, "B response", refs)

    def build_pilot(self):
        calls = [call for name in TOPOLOGIES for call in self.calls(name)]
        with patch.object(ModelClient, "complete", side_effect=calls):
            main(self.args + ["--live", "--probes", "T01"])

    def freeze_pilot(self):
        fixed = self.out.parent / "fixed"
        with patch.object(ModelClient, "complete", side_effect=AssertionError("Offline only")):
            main(["evaluate", "topology-freeze", "--run", str(self.out),
                  "--directory", str(self.root), "--output", str(fixed)])
        self.out = self.out.parent / "replay"
        self.args = ["evaluate", "topology", "--directory", str(self.root), "--output", str(self.out),
                     "--fixed-inputs", str(fixed)]
        return fixed / "manifest.json"

    def fixed_calls(self):
        calls = []
        for name in TOPOLOGIES:
            original = self.calls(name)
            if name in ("centralized", "hybrid"):
                calls.append(original[6])
            calls.extend([original[-4], original[-1]])
        return calls

    def ablation_calls(self):
        calls = self.fixed_calls()
        calls[4] = response("assign_challenges", reason="private chair rationale",
                            epictetus=dict(node="p1", challenge="scope"),
                            epicurus=dict(node="p1", challenge="scope"))
        calls[4]["usage"] = dict(prompt_tokens=12, completion_tokens=5)
        return calls[:5] + calls[8:] + calls[8:]

    def quality_fixture(self, *, build=True):
        if build:
            self.build_pilot()
        dataset, judge = self.out.parent / "dataset", self.out.parent / "judge"
        build_dataset(self.out, self.root, dataset)
        jobs = schedule(dataset)
        index = [json.loads(line) for line in (dataset / "index.jsonl").read_text().splitlines()]
        metadata = {r["sample_id"]: r for r in index}
        attempts = []
        for (view, sid), (rule, _) in jobs.items():
            r = metadata[sid]
            score = 1
            if r["round_id"] == 2 and r["topology"] == "independent":
                score = 0
            elif r["round_id"] == 2 and r["topology"] == "hybrid":
                score = 2
            data = {key: dict(score=score, reason="Fixture", evidence_refs=[min(v) for v in c.groups.values()])
                    for key, c in rule.criteria.items()}
            metrics = dict(model=self.client.model, agent_id="judge", stage=view, llm_calls=1,
                           request_errors=0, input_tokens=10, output_tokens=3, llm_ms=5,
                           cache_hits=4, cache_misses=6)
            attempts.append(dict(rule.validate(data), metrics=metrics))
        error = dict(attempts[0], error_type="validation", error="Rejected")
        error.pop("grades")
        judge.mkdir()
        (judge / "config.json").write_text(json.dumps(configuration(self.client, jobs)))
        (judge / "results.json").write_text(json.dumps([error, *attempts]))
        return dataset, judge
