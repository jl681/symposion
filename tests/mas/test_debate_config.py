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
from symposion.web.sessions import inspect_memory, inspect_retrieval, prepare, snapshot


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

    def test_primary_launch_runs_the_full_decision_sequence_and_commits_memory(self):
        self.cli("--session", "primary")
        saved = self.store.load("primary")
        config = DebateConfig.from_saved(saved)
        self.assertEqual(config.agents, DEFAULT_AGENTS)
        self.assertEqual(config.topology, "decentralized")
        self.assertEqual(config.flags(), dict(live=True, matched_rounds=False, dynamic_termination=False,
                                               structured_arguments=True, peer_understanding=True,
                                               dialogue_acts=True, belief_revision=True))
        self.assertEqual(saved.config["memory"], "full")
        rounds = snapshot(self.store, saved.debate_id)["rounds"]
        self.assertEqual([r["stage"] for r in rounds], ["opening", "response", "response"])
        for row in rounds:
            self.assertEqual(len(row["messages"]), 2)
            for message in row["messages"]:
                self.assertEqual(set(message["recipient_ids"]), set(DEFAULT_AGENTS) - {message["sender_id"]})
                if row["round_id"] > 1:
                    self.assertEqual(message["act"], "clarify")
        for speaker in DEFAULT_AGENTS:
            view = inspect_memory(self.store, saved.debate_id, 3, speaker)
            self.assertCountEqual([r["kind"] for r in view["records"]], ["belief", "peer_reading", "peer_reading"])

    def test_primary_launch_preserves_optional_controls_and_matched_baseline(self):
        self.cli("--session", "recall", "--memory", "recall", "--dynamic-termination")
        saved = self.store.load("recall")
        self.assertEqual(DebateConfig.from_saved(saved).termination, TerminationPolicy(2, 5))
        for speaker in DEFAULT_AGENTS:
            self.assertGreater(inspect_retrieval(self.store, saved.debate_id, 3, speaker)["memory_chars"], 0)

        self.cli("--session", "matched", "--matched-rounds")
        matched = self.store.load("matched")
        self.assertTrue(matched.config["structured_arguments"])
        self.assertFalse(matched.config["peer_understanding"])
        self.assertEqual(len(snapshot(self.store, matched.debate_id)["rounds"]), 2)
        self.cli("--session", "manual", "--no-structured-arguments")
        manual = DebateConfig.from_saved(self.store.load("manual"))
        self.assertFalse(manual.structured_arguments)
        self.assertFalse(manual.belief_revision)

    def test_launch_cannot_select_a_topology_or_start_an_obsolete_command(self):
        with patch.object(ModelClient, "configure") as configure:
            for topology in TOPOLOGIES:
                with self.subTest(topology=topology), self.assertRaises(SystemExit) as error:
                    self.cli("--session", "obsolete", "--topology", topology)
                self.assertEqual(error.exception.code, 2)
                with self.assertRaisesRegex(ValueError, "Unknown debate options"):
                    DebateConfig.for_launch(QUESTION, DEFAULT_AGENTS, {"topology": topology})
            configure.assert_not_called()
        self.assertEqual(self.store.list_debates(), ())

    def test_two_named_speakers_can_be_followed_by_the_question(self):
        self.cli("--session", "question", "--agents", "epicurus", "epictetus", "What is pleasure?")
        config = DebateConfig.from_saved(self.store.load("question"))
        self.assertEqual(config.question, "What is pleasure?")
        self.assertEqual(config.agents, ("epicurus", "epictetus"))
        self.assertEqual(config.topology, "decentralized")

    @unittest.skipUnless(find_spec("fastapi"), "Install the ui extra")
    def test_primary_api_matches_cli_and_respects_disabled_features(self):
        from symposion.web.api import NewDebate

        self.cli("--session", "cli")
        primary = DebateConfig.from_saved(self.store.load("cli"))
        request = NewDebate(live=True, name="api")
        web, _ = prepare(self.store, request)
        self.assertEqual(primary, DebateConfig.from_saved(web))
        self.assertTrue(request.belief_revision)
        properties = NewDebate.model_json_schema()["properties"]
        self.assertNotIn("topology", properties)
        for field in ("structured_arguments", "peer_understanding", "dialogue_acts", "belief_revision"):
            self.assertNotIn("default", properties[field])
        no_revision = NewDebate(live=True, name="direct", belief_revision=False)
        self.assertTrue(no_revision.dialogue_acts and no_revision.peer_understanding)
        self.assertFalse(no_revision.belief_revision)
        partial = NewDebate(live=True, name="partial", peer_understanding=False)
        self.assertTrue(partial.structured_arguments)
        self.assertFalse(partial.peer_understanding or partial.dialogue_acts or partial.belief_revision)
        with self.assertRaisesRegex(ValueError, "requires --dialogue-acts"):
            NewDebate(live=True, name="conflict", dialogue_acts=False, belief_revision=True)

    def test_explicit_conflicts_fail_before_model_setup(self):
        for flag, missing in (("belief_revision", "dialogue-acts"),
                              ("dynamic_termination", "dialogue-acts"),
                              ("dialogue_acts", "peer-understanding"),
                              ("peer_understanding", "structured-arguments")):
            with self.subTest(flag=flag):
                with self.assertRaisesRegex(ValueError, f"requires --{missing}"):
                    DebateConfig.resolve(QUESTION, DEFAULT_AGENTS, "decentralized", {flag: True})
        with patch.object(ModelClient, "configure") as configure:
            for args in (("--no-dialogue-acts", "--belief-revision"),
                         ("--no-structured-arguments", "--matched-rounds"),
                         ("--no-peer-understanding", "--dynamic-termination")):
                with self.subTest(args=args), self.assertRaises(SystemExit):
                    self.cli("--session", "strict", *args)
        configure.assert_not_called()
        self.assertEqual(self.store.list_debates(), ())

    def test_invalid_experiment_settings_are_rejected(self):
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
                DebateConfig.resolve(QUESTION, DEFAULT_AGENTS, topology, options)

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
        self.cli("--session", "stored", "--dynamic-termination", "--memory", "recall")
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

        for flag, opts in (
            ("--matched-rounds", dict(matched_rounds=True)),
            ("--dynamic-termination", dict(dynamic_termination=True)),
            ("--no-belief-revision", dict(belief_revision=False)),
            ("--no-dialogue-acts", dict(dialogue_acts=False)),
            ("--no-peer-understanding", dict(peer_understanding=False)),
            ("--no-structured-arguments", dict(structured_arguments=False)),
        ):
            with self.subTest(flag=flag):
                name = flag.removeprefix("--")
                self.cli("--session", name, "--memory", "recall", flag)
                cli = self.store.load(name)
                request = NewDebate(live=True, name="web-" + name, memory="recall", **opts)
                web, _ = prepare(self.store, request)
                self.assertEqual(cli.config, web.config)
                self.assertEqual(DebateConfig.from_saved(cli), DebateConfig.from_saved(web))

    def test_historical_chair_sessions_restore_implicit_structure(self):
        from tests.fixtures.saved_debates import seed_debate

        for topology in ("centralized", "hybrid"):
            with self.subTest(topology=topology):
                saved = seed_debate(self.store, topology, topology, stop_after=0)
                old = replace(saved, config=dict(saved.config, structured_arguments=False))
                self.assertTrue(DebateConfig.from_saved(old).structured_arguments)
                self.assertEqual(DebateConfig.from_saved(old), DebateConfig.from_saved(saved))
