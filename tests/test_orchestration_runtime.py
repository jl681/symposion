import unittest
from contextlib import redirect_stdout
from io import StringIO
from unittest.mock import Mock

from symposion.agent.profile import EPICTETUS_PROFILE, EPICURUS_PROFILE
from symposion.knowledge.corpus import Corpus
from symposion.mas.centralized import run_centralized
from symposion.mas.runtime import OrchestrationRuntime, Participant, RoutingError
from symposion.paths import PACKAGE
from tests.test_independent import opening
from tests.test_structured_exchange import structured_turn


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
        second = runtime.run_round("objection", recipients=self.routes)
        self.assertFalse(second.complete)
        self.assertEqual(second.contexts[0].inbox, (first.messages[1],))
        self.assertEqual(second.contexts[1].inbox, (first.messages[0],))
        self.assertIsNone(second.messages[0])
        self.assertIsNotNone(second.messages[1])
        self.assertEqual(second.results[1].metrics["llm_calls"], 3)
        self.assertEqual(runtime.completed, first.messages)
        self.assertEqual(runtime.next_round, 2)
        with self.assertRaises(RuntimeError):
            runtime.run_round("reply", recipients=self.routes)
        self.assertEqual(self.client.complete.call_count, 10)

    def test_invalid_routes_block_all_calls(self):
        for topology, routes in (
            ("independent", self.routes), ("centralized", self.routes),
            ("decentralized", {**self.routes, "epicurus": "chair"}),
            ("decentralized", {"epictetus": "epicurus"}),
        ):
            with self.subTest(topology=topology), self.assertRaises(RoutingError):
                self.runtime(topology).run_round("opening", recipients=routes)
        self.client.complete.assert_not_called()

    def test_independent_results_are_private(self):
        runtime = self.runtime("independent")
        self.client.complete.side_effect = opening(self.a, 2) + opening(self.b, 1)
        batch = runtime.run_round("opening")
        self.assertTrue(batch.complete)
        self.assertEqual(batch.messages, (None, None))
        self.assertEqual(runtime.completed, ())
        self.assertEqual([r.agent_id for r in batch.results], list(runtime.ids))

    def test_failed_opening_never_reaches_chair(self):
        self.client.complete.side_effect = structured_turn(self.a, "A") + [OSError("offline")]
        results, plan, replies = run_centralized("Pain?", self.roster, self.client)
        self.assertIsNotNone(results[0].answer)
        self.assertIn("offline", results[1].error)
        self.assertIsNone(plan)
        self.assertEqual(replies, ())
        self.assertEqual(self.client.complete.call_count, 4)
