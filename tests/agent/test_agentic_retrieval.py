import unittest

from symposion.agent.actions import Answer, Read, Search
from symposion.agent.runtime import run
from symposion.agent.turn_request import build_request
from symposion.cli.run import QUESTION
from symposion.knowledge.corpus import Corpus
from symposion.agent.policy import parse_action
from tests.fixtures.responses import response


class RetrievalLoopTests(unittest.TestCase):
    def setUp(self):
        self.corpus = Corpus()
        self.first, self.second = [hit.id for hit in self.corpus.search("opinion")]

    def play(self, *actions):
        steps = iter(actions)
        return run(QUESTION, lambda _: next(steps), self.corpus, len(actions))

    def test_multiple_searches_contribute_evidence(self):
        state, answer = self.play(Search("opinion"), Read(self.first), Search("infallible"),
                                  Read(self.second), Answer("", "Fallibility", "", (self.first, self.second)))
        self.assertEqual(state.step, 5)
        self.assertEqual(answer.citations, (self.first, self.second))

    def test_empty_search_then_recovery_and_multiple_citations(self):
        replies = iter([
            response("search", query="zzzmissing"),
            response("search", query="opinion"),
            response("read", passage_id=self.first),
            response("read", passage_id=self.second),
            response("answer", clarification="Who?", interpretation="Fallibility",
                     application="Check the premise", citations=[self.first, self.second]),
        ])
        schemas = []

        def decide(state):
            request = build_request(state, "fixture")
            schemas.append({t["function"]["name"]: t["function"]["parameters"]["properties"]
                            for t in request["tools"]})
            return parse_action(next(replies), retrieval=True)

        state, answer = run(QUESTION, decide, self.corpus, 5)
        self.assertFalse(state.searches[0].results)
        self.assertEqual(list(schemas[1]), ["search"])
        self.assertNotIn("answer", schemas[2])
        self.assertEqual(schemas[3]["read"]["passage_id"]["enum"], [self.second])
        self.assertEqual(schemas[3]["answer"]["citations"]["items"]["enum"], [self.first])
        self.assertNotIn("read", schemas[4])
        self.assertEqual(answer.citations, (self.first, self.second))

    def test_reject_invalid_actions(self):
        search = Search("opinion")
        read = Read(self.first)
        for actions in [(read,), (search, read, read), (search, Search("Opinion! opinion")),
                        (Search("幸福"),)]:
            with self.subTest(actions=actions), self.assertRaises(ValueError):
                self.play(*actions)
        for keys in [(), (self.first, self.first), (self.first, self.second)]:
            with self.subTest(keys=keys), self.assertRaises(ValueError):
                self.play(search, read, Answer("Q", "I", "A", keys))

    def test_no_results_exhaust_budget(self):
        with self.assertRaisesRegex(RuntimeError, "budget"):
            self.play(Search("zzznothing"), Search("zzzmissing"))
