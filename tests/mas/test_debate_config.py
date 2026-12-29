"""Cross-interface contracts for new, saved and resumed debates."""

import unittest
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import replace
from importlib.util import find_spec
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from symposion.cli import main
from symposion.mas.config import (
    DEFAULT_AGENTS, OPTIONS, PROFILES, QUESTION, TOPOLOGIES, DebateConfig,
)
from symposion.mas.deliberation.termination import TerminationPolicy
from symposion.mas.memory.context_budget import ContextBudget, MEMORY_OPTIONS
from symposion.mas.persistence.storage import DebateStore, StoredParticipant
from symposion.models.client import ModelClient
from symposion.web.sessions import prepare


class DebateConfigTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        from tests.fixtures.model import provider
        local = provider()
        local.__enter__()
        self.addCleanup(local.__exit__, None, None, None)
        self.store = DebateStore(Path(tmp.name) / "sessions.db", "local")

    def cli(self, *args):
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            main(["debate", "--live", "--session-db", str(self.store.path), *args])

    def test_feature_prerequisites_are_strict_unless_requested(self):
        for flag, missing in (("belief_revision", "dialogue-acts"),
                              ("dynamic_termination", "dialogue-acts"),
                              ("dialogue_acts", "peer-understanding"),
                              ("peer_understanding", "structured-arguments")):
            with self.subTest(flag=flag):
                with self.assertRaisesRegex(ValueError, f"requires --{missing}"):
                    DebateConfig.resolve(QUESTION, DEFAULT_AGENTS, "decentralized", {flag: True})
        with patch.object(ModelClient, "configure") as configure, self.assertRaises(SystemExit):
            self.cli("--session", "strict", "--topology", "decentralized", "--belief-revision")
        configure.assert_not_called()
        self.assertEqual(self.store.list_debates(), ())

    def test_invalid_inputs_cannot_be_repaired_by_shortcuts(self):
        for topology, options in (
            ("hybrid", dict(belief_revision=True)),
            ("centralized", dict(peer_understanding=True)),
            ("independent", dict(structured_arguments=True)),
            ("decentralized", dict(matched_rounds=True, dialogue_acts=True)),
            ("decentralized", dict(min_rounds=2)),
            ("decentralized", dict(dynamic_termination=True, min_rounds=4, max_rounds=3)),
            ("decentralized", dict(dynamic_termination=True, max_rounds=True)),
            ("decentralized", dict(peer_understanding=1)),
            ("hybrid", dict(memory="window", memory_top_k=2)),
            ("hybrid", dict(api_key="unexpected")),
        ):
            with self.subTest(topology=topology, options=options), self.assertRaises(ValueError):
                DebateConfig.resolve(QUESTION, DEFAULT_AGENTS, topology, options, infer_prerequisites=True)

    def test_roster_and_generation_constraints(self):
        agents = (*DEFAULT_AGENTS, "mill")
        config = DebateConfig.resolve("Pain?", agents, "independent", dict(live=True))
        self.assertEqual(config.agents, agents)
        for roster, topology, live in (
            (agents, "hybrid", True),
            (("epicurus", "epicurus"), "independent", True), (("epictetus",), "independent", False),
        ):
            with self.subTest(roster=roster, topology=topology), self.assertRaises(ValueError):
                DebateConfig.resolve(QUESTION, roster, topology, dict(live=live))
        from symposion.mas.runner import run_configured
        config = DebateConfig.resolve(QUESTION, DEFAULT_AGENTS, "hybrid", {})
        from unittest.mock import Mock
        client = Mock()
        roster = [Mock(profile=PROFILES[name]) for name in DEFAULT_AGENTS]
        with self.assertRaisesRegex(ValueError, "live=True"):
            run_configured(config, roster, client)
        client.complete.assert_not_called()

    def test_saved_rules_pin_effective_defaults_and_reject_incomplete_options(self):
        self.cli("--session", "stored", "--topology", "decentralized", "--structured-arguments",
                 "--peer-understanding", "--dialogue-acts", "--dynamic-termination", "--memory", "recall")
        debate = self.store.load("stored")
        settings = DebateConfig.from_saved(debate)
        self.assertEqual(settings.context_budget, ContextBudget(1, 2048, 3))
        self.assertEqual(settings.termination, TerminationPolicy(2, 5))
        self.assertEqual(set(debate.config), set(OPTIONS))
        self.assertEqual((debate.config["min_rounds"], debate.config["max_rounds"]), (2, 5))
        legacy = {key: value for key, value in debate.config.items() if key not in MEMORY_OPTIONS}
        legacy.update(min_rounds=None, max_rounds=None)
        restored = DebateConfig.from_saved(replace(debate, config=legacy))
        self.assertIsNone(restored.context_budget)
        self.assertEqual(restored.termination, settings.termination)
        for data in (dict(legacy, memory="recall"), dict(debate.config, window_size=None),
                     dict(debate.config, dialogue_acts=False), dict(debate.config, live=1),
                     dict(debate.config, live=True, model=""), dict(debate.config, unexpected=True)):
            with self.subTest(data=data), self.assertRaises(ValueError):
                DebateConfig.from_saved(replace(debate, config=data))

    def test_inconsistent_saved_flags_fail_before_client_setup_on_both_paths(self):
        config = DebateConfig.resolve(QUESTION, DEFAULT_AGENTS, "decentralized", {})
        roster = tuple(StoredParticipant(PROFILES[key], "unused") for key in config.agents)
        saved = self.store.create("broken", QUESTION, config.topology, roster,
                                  config=dict(config.options("fixture"), belief_revision=True))
        with patch.object(ModelClient, "configure") as configure:
            with self.assertRaises(SystemExit) as error:
                self.cli("--resume", "broken")
            self.assertEqual(error.exception.code, 2)
            with self.assertRaisesRegex(ValueError, "requires --dialogue-acts"):
                prepare(self.store, None, saved)
        configure.assert_not_called()

    @unittest.skipUnless(find_spec("fastapi"), "Install the ui extra")
    def test_cli_and_web_save_equivalent_configurations(self):
        from symposion.web.api import NewDebate

        for topology in TOPOLOGIES:
            for matched in (False, True):
                with self.subTest(topology=topology, matched=matched):
                    name = f"{topology}-{matched}"
                    flags = ["--matched-rounds"] if matched else []
                    opts = dict(matched_rounds=matched)
                    if topology == "decentralized" and not matched:
                        opts.update(belief_revision=True, dynamic_termination=True)
                        flags.extend(["--structured-arguments", "--peer-understanding", "--dialogue-acts",
                                      "--belief-revision", "--dynamic-termination"])
                    self.cli("--session", name, "--topology", topology, "--memory", "recall", *flags)
                    cli = self.store.load(name)
                    request = NewDebate(live=True, name="web-" + name, topology=topology, memory="recall", **opts)
                    web, _ = prepare(self.store, request)
                    self.assertEqual(cli.config, web.config)
                    self.assertEqual(DebateConfig.from_saved(cli), DebateConfig.from_saved(web))
                    if topology in ("centralized", "hybrid"):
                        self.assertTrue(web.config["structured_arguments"])
                        old = replace(web, config=dict(web.config, structured_arguments=False))
                        if not matched:
                            self.assertEqual(DebateConfig.from_saved(old), DebateConfig.from_saved(web))
