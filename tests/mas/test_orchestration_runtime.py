import unittest
from contextlib import redirect_stdout
from io import StringIO
from unittest.mock import Mock, patch

from symposion.domain.profile import EPICTETUS_PROFILE, EPICURUS_PROFILE
from symposion.domain.turn import Turn
from symposion.knowledge.corpus import Corpus
from symposion.mas.memory.ownership import Ownership, RecordKind
from symposion.mas.runtime import OrchestrationRuntime, Participant, RoutingError
from symposion.mas.topology.centralized import run_centralized
from symposion.paths import PACKAGE
from tests.fixtures.debates import opening, structured_turn


class OrchestrationTests(unittest.TestCase):
    def setUp(self):
        capture = redirect_stdout(StringIO())
        capture.__enter__()
        self.addCleanup(capture.__exit__, None, None, None)
        self.roster = [Participant(p, Corpus(PACKAGE / "data" / p.agent_id))
                       for p in (EPICTETUS_PROFILE, EPICURUS_PROFILE)]
        self.client = Mock(model="fixture")
        self.a, self.b = [p.corpus.search("pain")[0].id for p in self.roster]
        self.routes = {"epictetus": "epicurus", "epicurus": "epictetus"}

    def runtime(self, topology="decentralized"):
        return OrchestrationRuntime("Pain?", self.roster, self.client, topology=topology,
                                    structured=topology == "centralized")

    def test_failed_round_is_auditable_but_not_published_or_retried(self):
        runtime = self.runtime()
        self.client.complete.side_effect = (opening(self.a, 1) + opening(self.b, 1)
                                            + [OSError("offline")] + opening(self.b, 2))
        first = runtime.run_round("opening", recipients=self.routes)
        self.assertTrue(first.complete)
        self.assertEqual(runtime.completed, first.messages)
        histories = [agent.session.turns for agent, _ in runtime.agents]
        expected = [[Turn("Pain?", result.answer)] for result in first.results]
        self.assertEqual(histories, expected)
        second = runtime.run_round("objection", recipients=self.routes)
        self.assertFalse(second.complete)
        self.assertEqual(second.contexts[0].inbox, (first.messages[1],))
        self.assertEqual(second.contexts[1].inbox, (first.messages[0],))
        self.assertIsNone(second.messages[0])
        self.assertIsNotNone(second.messages[1])
        self.assertEqual(second.results[1].metrics["llm_calls"], 3)
        self.assertEqual(histories, expected)
        self.assertEqual(runtime.completed, first.messages)
        self.assertEqual(runtime.next_round, 2)
        access = runtime.memory_access
        history = Ownership(access.user_id, access.debate_id, 1, RecordKind.HISTORY,
                            "epictetus", "epictetus")
        self.assertTrue(access.can_read("epictetus", history))
        self.assertFalse(self.runtime().memory_access.can_read("epictetus", history))
        self.assertEqual(access.inbox("epictetus"), (first.messages[1],))
        with self.assertRaises(RuntimeError):
            runtime.run_round("reply", recipients=self.routes)
        self.assertEqual(self.client.complete.call_count, 10)

    def test_first_success_stays_pending_while_second_speaker_runs(self):
        runtime = self.runtime()
        calls = iter(opening(self.a, 1))

        def complete(request):
            for agent, _ in runtime.agents:
                self.assertEqual(agent.session.turns, [])
            response = next(calls, None)
            if response is None:
                raise OSError("offline")
            return response

        self.client.complete.side_effect = complete
        batch = runtime.run_round("opening", recipients=self.routes)
        self.assertFalse(batch.complete)
        self.assertIsNotNone(batch.messages[0])
        self.assertIn("offline", batch.results[1].error)
        self.assertEqual(runtime.completed, ())
        self.assertEqual(runtime.next_round, 1)
        for agent, _ in runtime.agents:
            self.assertEqual(agent.session.turns, [])

    def test_failed_publication_does_not_commit_fixed_openings(self):
        source = self.runtime("centralized")
        self.client.complete.side_effect = structured_turn(self.a, "A") + structured_turn(self.b, "B")
        routes = dict.fromkeys(source.ids, "chair")
        source.run_round("opening", recipients=routes)
        fixed = [Participant(a.profile, a.corpus, a.session.turns[0]) for a, _ in source.agents]
        replay = OrchestrationRuntime("Pain?", fixed, self.client, topology="centralized", structured=True)
        with patch("symposion.mas.runtime._publication", side_effect=ValueError("invalid message")):
            with self.assertRaisesRegex(ValueError, "invalid message"):
                replay.run_round("opening", recipients=routes)
        self.assertTrue(replay.failed)
        self.assertEqual(replay.completed, ())
        self.assertEqual(replay.next_round, 1)
        for agent, _ in replay.agents:
            self.assertEqual(agent.session.turns, [])
        self.assertEqual(self.client.complete.call_count, 6)

    def test_invalid_routes_block_all_calls(self):
        for topology, routes in (
            ("independent", self.routes), ("centralized", self.routes),
            ("decentralized", {**self.routes, "epicurus": "chair"}),
            ("decentralized", {"epictetus": "epicurus"}),
        ):
            with self.subTest(topology=topology), self.assertRaises(RoutingError):
                self.runtime(topology).run_round("opening", recipients=routes)
        self.client.complete.assert_not_called()

    def test_interrupted_commit_restores_both_private_histories_and_public_round(self):
        runtime = self.runtime()
        self.client.complete.side_effect = (opening(self.a, 1) + opening(self.b, 1)
                                            + opening(self.a, 2) + opening(self.b, 2))
        first = runtime.run_round("opening", recipients=self.routes)
        sessions = [agent.session for agent, _ in runtime.agents]
        histories = [tuple(session.turns) for session in sessions]
        commit = sessions[1].commit_turn

        def interrupt_after_append(*args, **kwargs):
            commit(*args, **kwargs)
            raise RuntimeError("interrupted")

        with patch.object(sessions[1], "commit_turn", side_effect=interrupt_after_append):
            with self.assertRaisesRegex(RuntimeError, "interrupted"):
                runtime.run_round("objection", recipients=self.routes)
        self.assertEqual([tuple(s.turns) for s in sessions], histories)
        self.assertEqual(runtime.completed, first.messages)
        self.assertEqual(runtime.next_round, 2)
        self.assertTrue(runtime.failed)

    def test_round_sessions_have_no_chat_side_effects(self):
        runtime = self.runtime()
        for agent, _ in runtime.agents:
            for name in ("store", "structured_memory", "recall", "memories", "_encoder"):
                self.assertFalse(hasattr(agent.session, name))
            self.assertEqual([tool.name for tool in agent.session.registry], ["search", "read", "answer"])
        self.client.complete.side_effect = opening(self.a, 1) + opening(self.b, 1)
        self.assertTrue(runtime.run_round("opening", recipients=self.routes).complete)
        self.assertEqual(self.client.complete.call_count, 6)

    def test_independent_results_are_private(self):
        runtime = self.runtime("independent")
        self.client.complete.side_effect = opening(self.a, 2) + opening(self.b, 1)
        batch = runtime.run_round("opening")
        self.assertTrue(batch.complete)
        self.assertEqual(batch.messages, (None, None))
        self.assertEqual(runtime.completed, ())
        self.assertEqual([r.agent_id for r in batch.results], list(runtime.ids))
        for (agent, _), result in zip(runtime.agents, batch.results):
            self.assertEqual(agent.session.turns, [Turn("Pain?", result.answer)])

    def test_failed_opening_never_reaches_chair(self):
        self.client.complete.side_effect = structured_turn(self.a, "A") + [OSError("offline")]
        results, plan, replies = run_centralized("Pain?", self.roster, self.client)
        self.assertIsNotNone(results[0].answer)
        self.assertIn("offline", results[1].error)
        self.assertIsNone(plan)
        self.assertEqual(replies, ())
        self.assertEqual(self.client.complete.call_count, 4)
