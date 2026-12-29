import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from unittest.mock import Mock, patch

from symposion.agent.session import Session
from symposion.cli import main
from symposion.knowledge.corpus import Corpus

from tests.fixtures.responses import replies


class ChatTests(unittest.TestCase):
    def setUp(self):
        self.corpus = Corpus()
        self.first, self.second = [h.id for h in self.corpus.search("opinion")]
        self.client = Mock(model="fixture")
        self.session = Session()
        output = redirect_stdout(StringIO())
        output.__enter__()
        self.addCleanup(output.__exit__, None, None, None)

    def test_history_visible_but_tools_and_budget_reset(self):
        self.client.complete.side_effect = replies(self.first) + replies(self.second)
        self.session.ask("Suppress it?", self.corpus, self.client)
        self.session.ask("Why?", self.corpus, self.client)
        requests = [call.args[0] for call in self.client.complete.call_args_list[3:]]
        for step, request in enumerate(requests):
            system, question, answer, current = request["messages"]
            self.assertEqual(question, {"role": "user", "content": "Suppress it?"})
            self.assertEqual(answer["role"], "assistant")
            self.assertEqual(json.loads(answer["content"])["citations"], [self.first])
            context = json.loads(current["content"])
            self.assertEqual(context["question"], "Why?")
            self.assertEqual(context["steps_left"], 6 - step)
        initial = json.loads(requests[0]["messages"][-1]["content"])
        self.assertFalse(initial["observations"] or initial["searches"])
        self.assertEqual([t["function"]["name"] for t in requests[0]["tools"]], ["search"])
        schema = requests[-1]["tools"][-1]["function"]["parameters"]["properties"]
        self.assertEqual(schema["citations"]["items"]["enum"], [self.second])
        self.assertFalse(Session().turns)

    def test_previous_citation_rejected_and_failed_turn_not_saved(self):
        self.client.complete.side_effect = replies(self.first) + [replies(self.first)[-1]]
        self.session.ask("First", self.corpus, self.client)
        with self.assertRaisesRegex(ValueError, "Unread citation"):
            self.session.ask("Second", self.corpus, self.client)
        self.assertEqual([turn.question for turn in self.session.turns], ["First"])

    def test_commands_and_recovery(self):
        self.client.complete.side_effect = [OSError("offline")] + replies(self.first) * 2
        inputs = ["", "failed", "first", "/history", "/reset", "next", "/exit"]
        with patch("symposion.cli.chat.setup", return_value=(self.client, self.corpus)), \
                patch("builtins.input", side_effect=inputs), \
                redirect_stdout(StringIO()) as log, redirect_stderr(StringIO()) as errors:
            main(["chat", "--live"])
        self.assertIn("not saved", errors.getvalue())
        self.assertIn("Completed turns: 1", log.getvalue())
        self.assertEqual(self.client.complete.call_count, 7)
        self.assertEqual(len(self.client.complete.call_args.args[0]["messages"]), 2)

    def test_six_turn_context_experiment(self):
        for size, start in [(None, 1), (3, 3), (5, 1)]:
            with self.subTest(window=size):
                session = Session(window_size=size)
                client = Mock(model="fixture")
                client.complete.side_effect = replies(self.first) * 6
                for question in range(1, 7):
                    session.ask(str(question), self.corpus, client)
                self.assertEqual([t.question for t in session.turns], list("123456"))
                for call in client.complete.call_args_list[-3:]:
                    history = call.args[0]["messages"][1:-1]
                    self.assertEqual([m["content"] for m in history[::2]],
                                     [str(i) for i in range(start, 6)])
                    self.assertEqual([m["role"] for m in history],
                                     ["user", "assistant"] * (6 - start))

    def test_window_trace_and_reset(self):
        responses = replies(self.first) * 5
        responses[0]["usage"] = {"prompt_tokens": 42}
        self.client.complete.side_effect = responses
        self.client.prepare.side_effect = lambda request: request
        inputs = ["one", "two", "three", "/history", "/reset", "four", "five", "/exit"]
        with patch("symposion.cli.chat.setup", return_value=(self.client, self.corpus)), \
                patch("builtins.input", side_effect=inputs), redirect_stdout(StringIO()) as log, redirect_stderr(StringIO()):
            main(["chat", "--live", "--window-size", "1", "--trace"])
        self.assertIn("Completed turns: 3", log.getvalue())
        self.assertIn("selected: 2-2 | omitted: 1", log.getvalue())
        self.assertEqual(log.getvalue().count("Memory: window(1) | completed: 0"), 2)
        self.assertIn('Token usage: {"prompt_tokens": 42}', log.getvalue())

    def test_invalid_window_options(self):
        for size in ("0", "-1"):
            with self.subTest(size=size), redirect_stderr(StringIO()), self.assertRaises(SystemExit):
                main(["chat", "--live", "--window-size", size])

    def test_chat_has_no_saved_session_or_memory_commands(self):
        with patch("symposion.cli.chat.setup", return_value=(self.client, self.corpus)), \
                patch("sqlite3.connect", side_effect=AssertionError("Unexpected SQLite access")), \
                patch("builtins.input", side_effect=["/memory", "/history", "/exit"]), \
                redirect_stdout(StringIO()) as log:
            main(["chat", "--live"])
        self.assertIn("Unknown command", log.getvalue())
        self.assertIn("Completed turns: 0", log.getvalue())
        self.client.complete.assert_not_called()
