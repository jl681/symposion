import json
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from symposion.cli import main
from symposion.evaluation import routing
from symposion.knowledge.corpus import Corpus
from tests.test_chat import replies
from tests.test_llm_policy import response


class RoutingEvaluationTests(unittest.TestCase):
    def setUp(self):
        self.cases = {c["id"]: c for c in json.loads(routing.DATA.read_text(encoding="utf-8"))}
        self.client = Mock(model="fixture")
        self.corpus = Corpus()
        self.key = self.corpus.search("opinion")[0].id
        self.encode = Mock(side_effect=lambda q, texts: [[1]] * (1 + len(texts)))
        output = redirect_stdout(StringIO())
        output.__enter__()
        self.addCleanup(output.__exit__, None, None, None)

    def trial(self, key, *steps):
        self.client.complete.side_effect = steps
        return routing.evaluate_case(self.cases[key], routing.load_pilot(), self.client,
                                     self.corpus, self.encode)

    def test_no_hits_requires_actual_recall(self):
        answer = response("answer_from_memory", text="Unknown")
        missed = self.trial("R05", answer)
        self.assertTrue(missed["completed"])
        self.assertFalse(missed["evidence_ok"])
        self.assertFalse(missed["intent_ok"])
        actual = self.trial("R05", response("recall_memory", query="tax", subject="user",
                                            required_term="遗产税"), answer)
        self.assertTrue(actual["evidence_ok"])
        self.encode.assert_not_called()
        result = routing.summarize([missed, actual])
        self.assertEqual(result["routing_accuracy"], .5)
        self.assertEqual(result["intent_accuracy"], .5)
        self.assertEqual(result["llm_calls"], 3)
        self.assertIsNone(result["input_tokens"])

    def test_wrong_scope_and_unnecessary_corpus(self):
        row = self.trial("R05", response("recall_memory", query="tax", subject="user",
                                        evidence_scope="hybrid", required_term="遗产税"), *replies(self.key))
        self.assertTrue(row["completed"])
        self.assertFalse(row["intent_ok"])
        self.assertEqual(row["forbidden"], ["search", "read", "answer"])
        self.assertFalse(row["route_ok"])

    def answer(self, interpretation="I", citations=None):
        return response("answer", clarification="", interpretation=interpretation,
                        application="  ", citations=[self.key] if citations is None else citations)

    def test_optional_sections_need_no_retry(self):
        row = self.trial("R06", *replies(self.key)[:2], self.answer())
        self.assertEqual(row["answer"]["application"], "")
        self.assertEqual(row["corrections"], [])
        self.assertEqual(row["metrics"]["llm_calls"], 3)

    def test_correction_only_reissues_answer_with_existing_context(self):
        row = self.trial("R06", *replies(self.key)[:2], self.answer(" "), self.answer())
        self.assertEqual(row["actions"], ["search", "read", "answer"])
        self.assertEqual(row["metrics"]["llm_calls"], 4)
        original, retry = [call.args[0] for call in self.client.complete.call_args_list[-2:]]
        self.assertEqual(original["messages"][1:], retry["messages"][1:])
        self.assertIn("answer.interpretation", retry["messages"][0]["content"])
        self.assertEqual([t["function"]["name"] for t in retry["tools"]], ["answer"])
        self.assertEqual(routing.summarize([row])["corrected_answers"], 1)

    def test_invalid_answer_keeps_partial_trajectory(self):
        row = self.trial("R06", *replies(self.key)[:2], self.answer(""), self.answer(""))
        self.assertFalse(row["completed"])
        self.assertEqual(row["actions"], ["search", "read"])
        self.assertIn("nonempty answer.interpretation", row["error"])
        self.assertEqual(row["metrics"]["llm_calls"], 4)
        self.assertEqual(len(row["corrections"]), 1)

    def test_correction_cannot_search_or_cite_unread_passages(self):
        for reply in (response("search", query="again"), self.answer(citations=["unread"]),
                      self.answer(citations=[self.key, self.key])):
            row = self.trial("R06", *replies(self.key)[:2], self.answer(citations=[]), reply)
            self.assertFalse(row["completed"])
            self.assertEqual(row["metrics"]["llm_calls"], 4)
            self.assertEqual(row["actions"].count("search"), 1)

    def test_premature_answer_cannot_trigger_correction(self):
        row = self.trial("R06", self.answer(""))
        self.assertFalse(row["completed"])
        self.assertEqual(row["corrections"], [])

    def test_definition_and_window(self):
        row = self.trial("R09", response("recall_memory", query="autonomy", subject="user",
                                        kind="definition"), response("answer_from_memory", text="A"))
        self.assertEqual(row["hits"], [2])
        self.assertTrue(row["intent_ok"])
        self.assertEqual(len(self.encode.call_args.args[1]), 1)

    def test_hybrid_allows_either_source_first(self):
        case = self.cases["R07"]
        for actions in (["search", "read", "recall_memory", "answer"],
                        ["recall_memory", "search", "read", "answer"]):
            result = routing.score(case, actions, case["intent"], [Mock(turn_id=8)])
            self.assertTrue(result["route_ok"] and result["evidence_ok"])

    def test_r07_mixed_calls_preserve_raw_scope_in_both_orders(self):
        for reverse in (False, True):
            batch = response("recall_memory", query="speech", subject="user",
                             temporal_intent="latest", evidence_scope="dialogue")
            calls = batch["choices"][0]["message"]["tool_calls"]
            calls.extend(replies(self.key)[0]["choices"][0]["message"]["tool_calls"])
            if reverse:
                calls.reverse()
            row = self.trial("R07", batch, *replies(self.key)[1:])
            self.assertEqual(row["intent"]["evidence_scope"], "dialogue")
            self.assertEqual(row["hybrid_batches"], [dict(step=1, effective_scope="hybrid")])
            self.assertFalse(row["intent_ok"])
            self.assertTrue(row["route_ok"] and row["completed"])
            self.assertEqual(row["actions"], ["search", "recall_memory", "read", "answer"])
            self.assertEqual(row["metrics"]["llm_calls"], 3)
            second = self.client.complete.call_args_list[-2].args[0]
            state = json.loads(second["messages"][-1]["content"])
            self.assertEqual(state["recall_intent"]["evidence_scope"], "hybrid")

    def test_cli_preview_and_repeated_live_fixture(self):
        with TemporaryDirectory() as tmp, patch.object(
                routing.ModelClient, "configure", return_value=self.client) as configure:
            args = ["evaluate", "routing", "--probes", "R01", "--repeat", "2", "--output", tmp]
            main(args)
            configure.assert_not_called()
            self.assertFalse(list(Path(tmp).iterdir()))
            self.client.complete.return_value = response("answer_from_memory", text="OK")
            main([*args, "--live"])
            rows = (Path(tmp) / "per_trial.jsonl").read_text(encoding="utf-8").splitlines()
            self.assertEqual([json.loads(r)["iteration"] for r in rows], [1, 2])
            self.assertEqual(self.client.complete.call_args_list[0], self.client.complete.call_args_list[1])
            summary = json.loads((Path(tmp) / "summary.json").read_text())
            self.assertIsNone(summary["intent_accuracy"])
            self.assertEqual(summary["completion_rate"], 1)
