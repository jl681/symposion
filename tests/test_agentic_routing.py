import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import Mock, patch

from symposion.agent.actions import Answer, AnswerFromMemory, ActionBatch, Read, RecallMemory, Search
from symposion.agent.session import Session
from symposion.agent.dialogue import execute_turn
from symposion.agent.runtime import available_actions, run
from symposion.agent.state import Observation, State
from symposion.agent.storage import SessionStore
from symposion.evaluation.memory_dataset import load_pilot
from symposion.knowledge.corpus import Corpus
from tests.test_chat import replies
from tests.test_llm_policy import response


class AgenticRoutingTests(unittest.TestCase):
    def setUp(self):
        self.corpus = Corpus()
        self.key = self.corpus.search("opinion")[0].id
        self.client = Mock(model="mock")
        self.pilot = load_pilot()
        log = redirect_stdout(StringIO())
        log.__enter__()
        self.addCleanup(log.__exit__, None, None, None)

    def test_recent_answer_skips_recall_and_survives_restart(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "test.db"
            session = Session(store=SessionStore(path, "demo"), agentic=True,
                              window_size=1, recall=2)
            self.client.complete.side_effect = [response("answer_from_memory", text="No evidence")] * 3
            with patch.object(session, "_recall") as recall:
                for _ in range(3):
                    answer = session.ask("What did I say?", self.corpus, self.client)
                recall.assert_not_called()
            self.assertEqual(answer.citations, ())
            self.assertEqual(SessionStore(path, "demo").load(), session.turns)

    def test_recall_query_and_hybrid_citations(self):
        session = Session(turns=list(self.pilot.turns), agentic=True, window_size=1, recall=2)
        self.client.complete.side_effect = [
            response("recall_memory", query="speech restriction", subject="user", kind="claim",
                     temporal_intent="evolution", required_term="", evidence_scope="hybrid"), *replies(self.key)]
        with patch.object(session, "_recall", return_value=(self.pilot.memories[0],)) as recall:
            answer = session.ask("Compare my view with Mill", self.corpus, self.client)
            intent = RecallMemory("speech restriction", "user", "evolution", "claim", evidence_scope="hybrid")
            recall.assert_called_once_with("Compare my view with Mill", 8, False, intent=intent)
        self.assertEqual(answer.citations, (self.key,))
        requests = [call.args[0] for call in self.client.complete.call_args_list]
        names = [[t["function"]["name"] for t in r["tools"]] for r in requests]
        schema = requests[0]["tools"][names[0].index("recall_memory")]["function"]["parameters"]
        self.assertEqual(set(schema["required"]), set(vars(intent)))
        self.assertNotIn("answer", names[1])
        self.assertNotIn("answer_from_memory", names[2])
        for i, request in enumerate(requests[1:], 1):
            self.assertNotIn("recall_memory", names[i])
            context = json.loads(request["messages"][-1]["content"])
            self.assertEqual(context["steps_left"], 6 - i)
            self.assertEqual(context["recall_intent"], vars(intent))
            self.assertEqual(context["retrieved_memories"][0]["speaker"], "user")

    def test_invalid_intent_is_rejected_before_recall(self):
        recall = Mock()
        for field in ("subject", "kind", "temporal_intent", "evidence_scope"):
            self.client.complete.return_value = response("recall_memory", query="x", **{field: "invalid"})
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, field):
                execute_turn("topic", self.corpus, self.client, agentic=True, recall=recall)
        recall.assert_not_called()

    def test_hub_proxy_failure_keeps_session_alive(self):
        class ProxyError(Exception):
            pass

        module = Mock()
        module.SentenceTransformer.side_effect = [OSError("cache miss"), ProxyError("503")]
        session = Session(turns=list(self.pilot.turns), agentic=True, window_size=1, recall=2)
        session._local_memories.append(self.pilot.memories[0])
        self.client.complete.side_effect = [response("recall_memory", query="speech"),
                                            response("answer_from_memory", text="Unknown")]
        with patch.dict(sys.modules, sentence_transformers=module), redirect_stderr(StringIO()) as log:
            answer = session.ask("Speech?", self.corpus, self.client)
        self.assertIn("ProxyError", log.getvalue())
        self.assertEqual(answer.application, "Unknown")
        self.assertEqual(len(session.turns), 10)
        self.assertEqual(session.memories, [self.pilot.memories[0]])

    def test_empty_recall_is_visible(self):
        self.client.complete.side_effect = [response("recall_memory", query="tax"),
                                            response("answer_from_memory", text="Unknown")]
        execute_turn("Tax?", self.corpus, self.client, agentic=True, recall=lambda q: ())
        context = json.loads(self.client.complete.call_args.args[0]["messages"][-1]["content"])
        self.assertEqual(context["retrieved_memories"], [])
        tools = self.client.complete.call_args.args[0]["tools"]
        self.assertEqual([t["function"]["name"] for t in tools], ["answer_from_memory"])

    def test_dialogue_scope_blocks_corpus_even_with_hits(self):
        actions = iter([RecallMemory("tax", subject="user"), Search("inheritance tax")])
        with self.assertRaisesRegex(ValueError, "Unavailable action: Search"):
            run("My tax position?", lambda state: next(actions), self.corpus, max_steps=6,
                agentic=True, recall=lambda intent: self.pilot.memories[:1])

    def test_empty_hybrid_recall_allows_corpus(self):
        self.client.complete.side_effect = [
            response("recall_memory", query="tax", evidence_scope="hybrid"), *replies(self.key)]
        turn = execute_turn("Compare my view with Mill", self.corpus, self.client,
                            agentic=True, recall=lambda intent: ())
        self.assertEqual(turn.answer.citations, (self.key,))

    def test_runtime_rejects_unavailable_actions(self):
        for actions in ([Search("opinion"), AnswerFromMemory("bypass")],
                        [RecallMemory("a"), RecallMemory("b")],
                        [RecallMemory("a"), Answer("", "", "", ("T1",))]):
            with self.subTest(actions=actions), self.assertRaisesRegex(ValueError, "Unavailable"):
                run("test", lambda state: actions[state.step - 1], self.corpus,
                    agentic=True, recall=lambda q: ())
        with self.assertRaisesRegex(ValueError, "Unread citation"):
            actions = [Search("opinion"), Read(self.key), Answer("", "", "", ("T1",))]
            run("test", lambda s: actions[s.step - 1], self.corpus, agentic=True)

    def test_budget_and_legacy_boundary(self):
        state = State("test", observations=(Observation("x", "text"),))
        self.assertEqual(available_actions(state, 1, True), {Answer})
        self.client.complete.return_value = response("answer_from_memory", text="No evidence")
        with self.assertRaisesRegex(ValueError, "Unsupported tool"):
            execute_turn("test", self.corpus, self.client)

    def test_mixed_retrieval_preserves_both_sources(self):
        batch = response("recall_memory", query="freedom", evidence_scope="hybrid")
        batch["choices"][0]["message"]["tool_calls"].append(
            response("search", query="opinion")["choices"][0]["message"]["tool_calls"][0])
        self.client.complete.side_effect = [batch, *replies(self.key)[1:]]
        session = Session(turns=list(self.pilot.turns), agentic=True, window_size=1, recall=2)
        with patch.object(session, "_recall", return_value=self.pilot.memories[:1]), redirect_stderr(StringIO()) as log:
            answer = session.ask("Compare", self.corpus, self.client, metrics=True)
        self.assertEqual(answer.citations, (self.key,))
        metrics = json.loads(log.getvalue().splitlines()[-1])
        self.assertEqual(metrics["recall_hits"], [
            dict(turn_id=1, subject="user", source_field="question")])
        self.assertEqual(metrics["answer"]["llm_calls"], 3)
        second = self.client.complete.call_args_list[1].args[0]
        context = json.loads(second["messages"][-1]["content"])
        self.assertEqual(context["steps_left"], 4)
        self.assertEqual(context["searches"][0]["query"], "opinion")
        self.assertEqual(context["retrieved_memories"][0]["turn_id"], 1)
        self.assertEqual([t["function"]["name"] for t in second["tools"]], ["search", "read"])

    def test_hybrid_budget_and_availability_checked_before_execution(self):
        pair = ActionBatch((RecallMemory("speech"), Search("opinion")))
        recall = Mock()
        with patch.object(self.corpus, "search") as search:
            with self.assertRaisesRegex(RuntimeError, "Insufficient steps"):
                run("Compare", lambda _: pair, self.corpus, max_steps=3, agentic=True, recall=recall)
            with self.assertRaisesRegex(ValueError, "Unavailable"):
                run("Compare", lambda _: pair, self.corpus, max_steps=6, agentic=True)
            recall.assert_not_called()
            search.assert_not_called()

    def test_hybrid_invalid_second_call_cannot_execute_first(self):
        batch = response("search", query="opinion")
        batch["choices"][0]["message"]["tool_calls"].append(
            response("recall_memory", query="speech", subject="bad")["choices"][0]["message"]["tool_calls"][0])
        self.client.complete.return_value = batch
        recall = Mock()
        with patch.object(self.corpus, "search") as search:
            with self.assertRaisesRegex(ValueError, "subject"):
                execute_turn("Compare", self.corpus, self.client, agentic=True, recall=recall)
            search.assert_not_called()
            recall.assert_not_called()

    def test_hybrid_exact_budget_and_empty_recall(self):
        actions = iter([ActionBatch((RecallMemory("speech"), Search("opinion"))),
                        Read(self.key), Answer("", "Supported", "", (self.key,))])
        state, answer = run("Compare", lambda _: next(actions), self.corpus, max_steps=4,
                            agentic=True, recall=lambda _: ())
        self.assertEqual(state.step, 4)
        self.assertEqual(state.recall_intent.evidence_scope, "hybrid")
        self.assertEqual(answer.citations, (self.key,))

    def test_explicit_hybrid_requires_corpus_after_recall(self):
        state = State("Compare", recall_intent=RecallMemory("speech", evidence_scope="hybrid"))
        self.assertEqual(available_actions(state, 5, True), {Search})

    def test_conflicting_answer_retries_once_without_running_tools(self):
        batch = response("recall_memory", query="tax")
        batch["choices"][0]["message"]["tool_calls"].append(
            response("answer_from_memory", text="premature")["choices"][0]["message"]["tool_calls"][0])
        recall = Mock()
        self.client.complete.side_effect = [batch, response("answer_from_memory", text="corrected")]
        with redirect_stderr(StringIO()):
            turn = execute_turn("test", self.corpus, self.client, agentic=True, recall=recall)
            self.assertEqual(turn.answer.application, "corrected")
            self.client.complete.side_effect = [batch, batch]
            with self.assertRaisesRegex(ValueError, "conflicting"):
                execute_turn("test", self.corpus, self.client, agentic=True, recall=recall)
        recall.assert_not_called()
        self.assertEqual(self.client.complete.call_count, 4)

    def test_conversation_restatement_is_not_extraction_evidence(self):
        session = Session(agentic=True, structured_memory=True)
        self.client.complete.side_effect = [
            response("answer_from_memory", text="You favored liberty."),
            response("record_memories", memories=[
                dict(kind="claim", quote="You favored liberty.", subject="mill_agent",
                     commitment="reported", source_field="application")])]
        with redirect_stderr(StringIO()) as log:
            session.ask("What did I say?", self.corpus, self.client)
        request = self.client.complete.call_args.args[0]
        data = json.loads(request["messages"][1]["content"])
        self.assertEqual(data["question"], "What did I say?")
        self.assertEqual(data["answer"]["application"], "")
        self.assertIn("Rejected memory", log.getvalue())
        self.assertEqual(session.memories, [])
        self.assertEqual(session.turns[-1].answer.application, "You favored liberty.")
