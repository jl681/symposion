"""Scripted debate prefixes shared by answer generation and grading tests."""

import json
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

from symposion.evaluation.debate_prefix import freeze
from symposion.mas.context_budget import ContextBudget
from symposion.mas.decentralized import run_decentralized
from symposion.mas.runner import structured_exchange_demo
from symposion.mas.transcript import exchange_row
from symposion.models.client import ModelClient
from tests.fixtures.arguments import entry
from tests.fixtures.debates import structured_call
from tests.fixtures.structured_exchange import StructuredExchangeTestCase


DEFAULT = ContextBudget(1, 2048)


def scores(rubric):
    return {name: entry(*(sorted(group)[0] for group in rule.groups.values()))
            for name, rule in rubric.criteria.items()}


def response(grades, *, legacy=False):
    if not legacy:
        grades = deepcopy(grades)
        for item in grades.values():
            item["evidence_refs"] = dict(zip(("current", "source"), item["evidence_refs"]))
    return dict(choices=[dict(message=dict(content=json.dumps(grades)), finish_reason="stop")],
                usage=dict(prompt_tokens=100, completion_tokens=30))


class DebateMemoryTestCase(StructuredExchangeTestCase):
    def setUp(self):
        super().setUp()
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "source.jsonl"
        self.output = self.path.parent / "comparison"
        self.model = ModelClient("deepseek", "fixture", "unused-secret")
        self.command = ["evaluate", "debate-memory-ablation", "--transcript", str(self.path),
                        "--output", str(self.output)]
        self.rows = self.source(True)
        self.write_rows(self.rows)
        self.cases = freeze(self.path, 3, DEFAULT)

    def source(self, beliefs):
        question = "Does pain restrict choice?"
        options = dict(structured=True, peer_understanding=True, dialogue_acts=True, belief_revision=beliefs)
        events = run_decentralized(question, self.roster, self.client, script_factory=structured_exchange_demo,
                                   **options)
        return [exchange_row(event, question=question, provider="deepseek", live=False, matched_rounds=False,
                             **options) for event in events]

    def write_rows(self, rows):
        self.path.write_text("".join(json.dumps(row) + "\n" for row in rows))

    def reply(self, request):
        ctx = json.loads(request["messages"][-1]["content"])
        key, = ctx["citable_passage_ids"]
        reply = structured_call("A fresh answer", key, [ctx["peer_reading"]["focus_ref"]])
        reply["usage"] = dict(prompt_tokens=10, completion_tokens=4)
        return reply
