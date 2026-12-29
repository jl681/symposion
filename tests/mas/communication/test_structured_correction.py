from symposion.mas.topology.decentralized import run_decentralized

from tests.fixtures.debates import structured_call, structured_turn
from tests.fixtures.responses import response
from tests.fixtures.structured_exchange import StructuredExchangeTestCase


class StructuredCorrectionTests(StructuredExchangeTestCase):
    def test_invalid_target_ref_gets_one_structured_correction(self):
        first, second = self.keys
        turns = (structured_turn(first, "Opening A") + structured_turn(second, "Opening B")
                 + structured_turn(first, "Placeholder")[:2]
                 + [structured_call("Wrong target", first, refs=("p9",)),
                    structured_call("Corrected target", first, refs=("p1",))]
                 + structured_turn(second, "Objection B", refs=("p1",))
                 + structured_turn(first, "Reply A", refs=("p1",))
                 + structured_turn(second, "Reply B", refs=("p1",)))
        self.client.complete.side_effect = turns

        events = run_decentralized("Pain?", self.roster, self.client, structured=True)

        self.assertEqual(len(events), 6)
        self.assertEqual(self.client.complete.call_count, 19)
        self.assertEqual(events[2].result.metrics["llm_calls"], 4)
        self.assertEqual(events[2].message.target_refs, ("p1",))
        self.assertIn("Corrected target", events[2].message.body)
        metrics = events[2].result.metrics
        self.assertFalse(metrics["first_pass_valid"])
        self.assertEqual(metrics["correction_count"], 1)
        self.assertEqual(metrics["correction_reasons"], ["Unknown target reference: p9"])
        self.assertTrue(metrics["recovered"])
        original, retry = [self.client.complete.call_args_list[i].args[0] for i in (8, 9)]
        self.assertEqual(original["messages"][1:], retry["messages"][1:])
        self.assertEqual([t["function"]["name"] for t in retry["tools"]], ["answer"])
        self.assertIn("Unknown target reference: p9", retry["messages"][0]["content"])
        self.assertIn("Allowed target_refs", retry["messages"][0]["content"])
        self.assertIn("p1", retry["messages"][0]["content"])

    def test_question_target_fails_after_one_retry(self):
        first, second = self.keys
        self.client.complete.side_effect = (
            structured_turn(first, "Opening A") + structured_turn(second, "Opening B")
            + structured_turn(first, "Wrong target", refs=("q1",))
            + [structured_call("Still wrong", first, refs=("t1",))]
            + structured_turn(second, "Objection B", refs=("p1",)))
        events = run_decentralized("Pain?", self.roster, self.client, structured=True)
        self.assertEqual(len(events), 4)
        self.assertIsNone(events[2].message)
        metrics = events[2].result.metrics
        self.assertIs(metrics["first_pass_valid"], False)
        self.assertIs(metrics["recovered"], False)
        self.assertEqual(metrics["correction_count"], 1)
        retry = self.client.complete.call_args_list[9].args[0]
        self.assertIn('Allowed target_refs: ["i1", "p1"]', retry["messages"][0]["content"])

    def test_opening_and_response_target_refs_corrections(self):
        first, second = self.keys
        turns = (structured_turn(first, "Placeholder")[:2]
                 + [structured_call("Untargeted opening", first, refs=("p1",)),
                    structured_call("Opening A", first)]
                 + structured_turn(second, "Opening B")
                 + structured_turn(first, "Placeholder")[:2]
                 + [structured_call("Untargeted objection", first),
                    structured_call("Objection A", first, refs=("p1",))]
                 + structured_turn(second, "Objection B", refs=("p1",))
                 + structured_turn(first, "Reply A", refs=("p1",))
                 + structured_turn(second, "Reply B", refs=("p1",)))
        self.client.complete.side_effect = turns

        events = run_decentralized("Pain?", self.roster, self.client, structured=True)

        self.assertEqual(len(events), 6)
        self.assertEqual(self.client.complete.call_count, 20)
        self.assertEqual(events[0].result.metrics["llm_calls"], 4)
        self.assertEqual(events[2].result.metrics["llm_calls"], 4)
        self.assertEqual(events[0].message.target_refs, ())
        self.assertEqual(events[2].message.target_refs, ("p1",))
        opening_retry = self.client.complete.call_args_list[3].args[0]
        self.assertIn("opening cannot target", opening_retry["messages"][0]["content"])
        response_retry = self.client.complete.call_args_list[10].args[0]
        self.assertIn("must target a node or inference",
                      response_retry["messages"][0]["content"])

    def test_unread_citation_and_missing_question_get_corrections(self):
        first, second = self.keys
        unread = response("answer", **{
            "argument": {
                "nodes": [
                    {"id": "t1", "role": "thesis", "basis": "interpretation",
                     "text": "Bad citation", "citations": []},
                    {"id": "p1", "role": "premise", "basis": "textual",
                     "text": "Unread source", "citations": ["epictetus_epicench_s9"]},
                    {"id": "q1", "role": "question", "basis": "interpretation",
                     "text": "Question?", "citations": []},
                ],
                "inferences": [{"id": "i1", "premises": ["p1"], "conclusion": "t1",
                                "warrant": "Warrant."}],
            },
            "target_refs": [],
        })
        missing_question = structured_call("No question", first, include_question=False)
        turns = (structured_turn(first, "Placeholder")[:2] + [unread, structured_turn(first, "Opening A")[-1]]
                 + structured_turn(second, "Opening B")
                 + structured_turn(first, "Objection A", refs=("p1",))[:2]
                 + [missing_question, structured_call("Objection A", first, refs=("p1",))]
                 + structured_turn(second, "Objection B", refs=("p1",))
                 + structured_turn(first, "Reply A", refs=("p1",))
                 + structured_turn(second, "Reply B", refs=("p1",)))
        self.client.complete.side_effect = turns

        events = run_decentralized("Pain?", self.roster, self.client, structured=True)

        self.assertEqual(len(events), 6)
        self.assertEqual(events[0].result.metrics["llm_calls"], 4)
        self.assertEqual(events[2].result.metrics["llm_calls"], 4)
        self.assertEqual(events[0].message.passage_ids, (first,))
        self.assertEqual(events[2].message.passage_ids, (first,))
        retry = self.client.complete.call_args_list[3].args[0]
        self.assertIn("Unread citation: epictetus_epicench_s9", retry["messages"][0]["content"])
        retry_question = self.client.complete.call_args_list[10].args[0]
        self.assertIn("question node", retry_question["messages"][0]["content"])
