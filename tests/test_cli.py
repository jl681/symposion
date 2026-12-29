import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from unittest.mock import patch

from symposion.cli import main


class CliTests(unittest.TestCase):
    def invoke(self, *args):
        with redirect_stdout(StringIO()) as output:
            main(args)
        return output.getvalue()

    def test_search_then_read_bundled_passage(self):
        hit, = json.loads(self.invoke("search", "opinion", "--top-k", "1"))
        passage = json.loads(self.invoke("read", hit["id"]))
        self.assertIn("opinion", passage["text"])

    def test_offline_run(self):
        self.assertIn("Step 5", self.invoke("run"))

    def test_preview(self):
        request = json.loads(self.invoke("policy", "--preview"))
        self.assertEqual(request["tools"][0]["function"]["name"], "read")

    def test_migrated_commands_are_rejected_before_chat_setup(self):
        with patch("symposion.agent.chat.setup") as setup:
            for flag in (["--session", "demo"], ["--structured-memory"], ["--recall", "2"],
                         ["--memory", "window"], ["--agentic"]):
                with self.subTest(flag=flag), redirect_stderr(StringIO()), self.assertRaises(SystemExit) as error:
                    main(["chat", "--live", *flag])
                self.assertEqual(error.exception.code, 2)
            setup.assert_not_called()
        for command in ("routing", "extraction", "memory-retrieval", "memory-answers", "costs"):
            with self.subTest(command=command), redirect_stderr(StringIO()), self.assertRaises(SystemExit) as error:
                main(["evaluate", command, "--help"])
            self.assertEqual(error.exception.code, 2)

    def test_debate_options_and_evaluations_are_still_registered(self):
        for command, options in [
            ("debate", ("--session", "--resume", "--memory", "--window-size", "--memory-top-k")),
            ("evaluate", ("retrieval", "topology-costs", "memory-isolation", "debate-memory-retrieval",
                          "debate-memory-ablation", "debate-memory-judge", "debate-memory-costs")),
        ]:
            with redirect_stdout(StringIO()) as log, self.assertRaises(SystemExit) as result:
                main([command, "--help"])
            self.assertEqual(result.exception.code, 0)
            for option in options:
                self.assertIn(option, log.getvalue())
