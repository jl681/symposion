import json
import subprocess
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from unittest.mock import patch

from symposion.cli import main
from symposion.paths import PACKAGE


class CliTests(unittest.TestCase):
    def invoke(self, *args):
        with redirect_stdout(StringIO()) as output:
            main(args)
        return output.getvalue()

    def test_all_registered_commands_and_evaluations_offer_help(self):
        from symposion.cli import COMMANDS
        from symposion.cli.evaluate import TARGETS

        commands = [(name,) for name in COMMANDS]
        commands.extend(("evaluate", name) for name in TARGETS)
        for args in commands:
            with self.subTest(command=args), redirect_stdout(StringIO()) as output:
                with self.assertRaises(SystemExit) as result:
                    main([*args, "--help"])
                self.assertEqual(result.exception.code, 0)
                self.assertIn("symposion " + " ".join(args), output.getvalue())

    def test_help_only_loads_the_selected_command(self):
        script = """
import sys
from contextlib import redirect_stdout
from io import StringIO
from symposion.cli import main
with redirect_stdout(StringIO()):
    try:
        main([*sys.argv[1:], "--help"])
    except SystemExit as result:
        assert result.code == 0
print(*sorted(name for name in sys.modules if name.startswith("symposion.")), sep="\\n")
"""
        for command, excluded in [
            ([], ("agent", "evaluation", "knowledge", "mas", "web")),
            (["ui"], ("agent", "evaluation", "knowledge", "mas", "replay", "web")),
            (["evaluate"], ("agent", "evaluation", "knowledge", "mas", "web")),
            (["evaluate", "retrieval"], ("evaluation.topology", "evaluation.memory", "mas", "web")),
            (["search"], ("agent", "evaluation", "mas", "web")),
            (["debate"], ("evaluation", "web")),
        ]:
            with self.subTest(command=command):
                modules = subprocess.check_output([sys.executable, "-BS", "-c", script, *command],
                                                  cwd=PACKAGE.parent, text=True).splitlines()
                prefixes = tuple("symposion." + name for name in excluded)
                self.assertEqual([m for m in modules if m.startswith(prefixes)], [])

    def test_search_then_read_bundled_passage(self):
        hit, = json.loads(self.invoke("search", "opinion", "--top-k", "1"))
        passage = json.loads(self.invoke("read", hit["id"]))
        self.assertIn("opinion", passage["text"])

    def test_removed_demos_never_start_paid_requests(self):
        with patch("symposion.models.client.ModelClient.configure") as configure:
            for args in (["demo"], ["policy", "--preview"], ["policy"], ["chat"], ["run"],
                         ["debate"], ["debate", "--liv"], ["serve", "--allow-liv"]):
                with self.subTest(args=args), redirect_stderr(StringIO()), self.assertRaises(SystemExit) as error:
                    main(args)
                self.assertEqual(error.exception.code, 2)
            configure.assert_not_called()

    def test_live_run_and_single_passage_policy(self):
        from tests.fixtures.model import provider
        from tests.fixtures.responses import replies, response
        from symposion.cli.policy import MILL
        from symposion.knowledge.corpus import Corpus
        from symposion.paths import DATA

        with provider() as calls:
            calls.side_effect = replies(Corpus(DATA).search("opinion")[0].id)
            self.assertIn("We can err.", self.invoke("run", "--live", "--directory", str(DATA)))
            self.assertEqual(calls.call_count, 3)
            key = next(iter(MILL))
            calls.side_effect = [response("read", passage_id=key),
                                 response("answer", clarification="Who?", interpretation="Consider happiness.",
                                          application="Compare harms.", citation=key)]
            self.assertIn("Consider happiness.", self.invoke("policy", "--live"))
            self.assertEqual(calls.call_count, 5)

    def test_migrated_commands_are_rejected_before_chat_setup(self):
        with patch("symposion.cli.chat.setup") as setup:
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

    def test_debate_help_has_one_schedule_and_separate_advanced_options(self):
        with redirect_stdout(StringIO()) as output, self.assertRaises(SystemExit) as result:
            main(["debate", "--help"])
        self.assertEqual(result.exception.code, 0)
        help_text = output.getvalue()
        self.assertIn("Decentralized", help_text)
        for removed in ("--topology", "independent", "centralized", "hybrid"):
            self.assertNotIn(removed, help_text.split())
        start, advanced = help_text.split("Advanced:")
        self.assertIn("--live", start)
        self.assertIn("--resume", start)
        self.assertIn("--no-belief-revision", advanced)
