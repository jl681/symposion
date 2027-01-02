"""One speaker's selected message stays fixed from deliberation through publication."""

import json
from dataclasses import asdict, replace

from symposion.mas.communication.context import AgentContext
from symposion.mas.config import DEFAULT_AGENTS, QUESTION
from symposion.mas.memory.context_budget import ContextBudget
from symposion.mas.memory.records import ArgumentRef
from symposion.mas.runtime import OrchestrationRuntime
from tests.fixtures.questions import revisit_opening
from tests.fixtures.responses import response
from tests.fixtures.structured_exchange import StructuredExchangeTestCase


def payload(request):
    return json.loads(request["messages"][-1]["content"])


class TargetRuntimeTests(StructuredExchangeTestCase):
    routes = dict(zip(DEFAULT_AGENTS, reversed(DEFAULT_AGENTS)))

    def start(self, budget=None, *, explicit=True):
        self.client.complete.side_effect = revisit_opening
        runtime = OrchestrationRuntime(
            QUESTION, self.roster, self.client, topology="decentralized", structured=True,
            exchange_options=dict(question_addressing=True, explicit_targets=explicit), context_budget=budget)
        opening = runtime.run_round("opening", recipients=self.routes, beliefs={})
        self.assertTrue(opening.complete)
        self.assertNotIn("target_selection", opening.results[0].metrics)
        second = self.respond(runtime, opening)
        self.assertTrue(second.complete)
        self.assertEqual(second.messages[0].act, "defer")
        if explicit:
            self.assertEqual(second.results[0].metrics["target_selection"]["llm_calls"], 0)
        self.client.complete.reset_mock()
        return runtime, second

    def respond(self, runtime, previous):
        return runtime.run_round("response", recipients=self.routes, peer_understanding=True,
                                 dialogue_acts=True, beliefs=previous.beliefs_after)

    def requests(self):
        return [call.args[0] for call in self.client.complete.call_args_list]

    def test_selected_opening_reaches_every_stage_and_only_its_question_changes(self):
        for budget in (None, ContextBudget(1), ContextBudget(1, 2048)):
            with self.subTest(budget=budget):
                runtime, second = self.start(budget)
                actor, peer = DEFAULT_AGENTS
                before = {t.ref: t.status for t in runtime.question_threads_for(actor)}
                earlier, later = ArgumentRef("1-epicurus", "q1"), ArgumentRef("2-epicurus", "q1")
                self.assertEqual((before[earlier], before[later]), ("responded", "unanswered"))
                third = self.respond(runtime, second)
                self.assertTrue(third.complete, third.results[0].error)
                first = third.contexts[0]
                self.assertEqual(first.target.id, earlier.message_id)
                self.assertEqual(first.inbox, runtime.memory_access.inbox(actor)[:2])
                result = third.results[0]
                self.assertEqual(result.metrics["target_selection"]["llm_calls"], 1)
                self.assertEqual(result.reading.message_id, earlier.message_id)
                self.assertEqual(result.revision.trigger_message, earlier.message_id)
                self.assertEqual(third.messages[0].target_message_id, earlier.message_id)
                self.assertEqual(third.messages[0].target_refs, ("q1",))
                self.assertEqual(runtime.memory_access.inbox(peer)[-1], third.messages[0])
                threads = {t.ref: t for t in runtime.question_threads_for(actor)}
                self.assertEqual((threads[earlier].status, threads[later].status), ("answered", "unanswered"))
                self.assertEqual([r.round_id for r in threads[earlier].responses], [2, 3])
                reading = next(m for m in runtime.private_memories_for(actor)
                               if m.memory_id == "peer_reading/3-epictetus")
                self.assertEqual(reading.refs, (earlier,))

                requests = self.requests()
                self.assertEqual([r["tools"][0]["function"]["name"] for r in requests[:4]],
                                 ["select_target", "read_peer", "revise_belief", "select_act"])
                self.assertEqual(len(requests), sum(r.metrics["llm_calls"] for r in third.results))
                graph = payload(requests[1])["argument"]
                for req in requests[2:4]:
                    self.assertEqual(payload(req)["peer_argument"], graph)
                    self.assertEqual(payload(req)["reading"]["message_id"], earlier.message_id)
                self.assertEqual(payload(requests[3])["own_previous_argument"],
                                 json.loads(json.dumps(asdict(second.messages[0].argument))))
                answer = payload(requests[4])
                self.assertEqual(answer["target_message_id"], earlier.message_id)
                self.assertEqual([m["id"] for m in answer["inbox"]], ["1-epicurus", "2-epicurus"])
                self.assertEqual(answer["inbox"][0]["argument"], graph)
                self.assertEqual(sum(m["role"] == "assistant" for m in requests[4]["messages"]),
                                 1 if budget else 2)
                self.assertNotIn("Private reason", str((requests, third.messages, result.metrics)))
                if budget and budget.max_memory_chars:
                    self.assertFalse(any(m["kind"] == "issue" and m["sources"][0]["message_id"] == earlier.message_id
                                         for m in answer["debate_memory"]))
                    self.assertTrue(any(m["kind"] == "peer_reading" for m in answer["debate_memory"]))

    def test_one_round_window_does_not_reopen_other_omitted_rounds(self):
        runtime, second = self.start(ContextBudget(1))
        third = self.respond(runtime, second)
        self.client.complete.reset_mock()
        fourth = self.respond(runtime, third)
        self.assertTrue(fourth.complete)
        self.assertEqual([m.round_id for m in fourth.contexts[0].inbox], [1, 2, 3])
        self.assertEqual([m["round_id"] for m in payload(self.requests()[4])["inbox"]], [1, 3])

    def test_speakers_choose_independently_from_the_same_snapshot(self):
        runtime, second = self.start(ContextBudget(1))

        def choose_different_rounds(request):
            ctx = payload(request)
            if "candidates" in ctx and ctx["reader_id"] == "epicurus":
                return response("select_target", target_message_id="2-epictetus", reason="Address the follow-up.")
            return revisit_opening(request)

        self.client.complete.side_effect = choose_different_rounds
        third = self.respond(runtime, second)
        self.assertTrue(third.complete)
        self.assertEqual([m.target_message_id for m in third.messages], ["1-epicurus", "2-epictetus"])
        selections = [payload(r) for r in self.requests() if "candidates" in payload(r)]
        self.assertEqual([[c["round_id"] for c in s["candidates"]] for s in selections], [[1, 2], [1, 2]])
        windows = {ctx["target_message_id"]: [m["id"] for m in ctx["inbox"]]
                   for ctx in map(payload, self.requests()) if "inbox" in ctx}
        self.assertEqual(windows, {"1-epicurus": ["1-epicurus", "2-epicurus"], "2-epictetus": ["2-epictetus"]})

    def test_answer_retry_keeps_the_selected_graph_and_focus(self):
        runtime, second = self.start(ContextBudget(1))
        attempted = False

        def wrong_focus(request):
            nonlocal attempted
            output = revisit_opening(request)
            fn = output["choices"][0]["message"]["tool_calls"][0]["function"]
            if not attempted and fn["name"] == "answer":
                attempted = True
                fn["arguments"] = json.dumps(dict(json.loads(fn["arguments"]), target_refs=["p1"]))
            return output

        self.client.complete.side_effect = wrong_focus
        third = self.respond(runtime, second)
        self.assertTrue(third.complete)
        self.assertTrue(third.results[0].metrics["recovered"])
        self.assertEqual(third.results[0].metrics["target_selection"]["llm_calls"], 1)
        retry, = (r for r in self.requests() if "Target message: 1-epicurus" in r["messages"][0]["content"])
        self.assertEqual(payload(retry)["target_message_id"], "1-epicurus")
        self.assertNotIn("target_refs", retry["tools"][0]["function"]["parameters"]["properties"])
        self.assertEqual(payload(retry)["peer_reading"]["focus_ref"], "q1")
        self.assertEqual(third.messages[0].target_refs, ("q1",))

    def test_invalid_partner_selection_blocks_the_entire_round(self):
        runtime, second = self.start(ContextBudget(1, 2048))
        before = runtime.memory_access
        actor, peer = DEFAULT_AGENTS
        records = runtime.private_memories_for(actor)

        def choose_uncommitted(request):
            if payload(request).get("reader_id") == peer and "candidates" in payload(request):
                return response("select_target", target_message_id="3-epictetus", reason="Unavailable")
            return revisit_opening(request)

        self.client.complete.side_effect = choose_uncommitted
        third = self.respond(runtime, second)
        self.assertFalse(third.complete)
        self.assertIsNotNone(third.messages[0])
        self.assertIsNone(third.messages[1])
        failed = third.results[1]
        self.assertIsNone(failed.reading)
        self.assertFalse(failed.metrics["target_selection"]["valid"])
        self.assertEqual(failed.metrics["llm_calls"], 2)
        self.assertEqual(runtime.memory_access, before)
        self.assertEqual(runtime.private_memories_for(actor), records)
        self.assertEqual([len(agent.session.turns) for agent, _ in runtime.agents], [2, 2])

    def test_legacy_protocol_keeps_the_latest_delivery(self):
        runtime, second = self.start(explicit=False)
        third = self.respond(runtime, second)
        self.assertTrue(third.complete)
        self.assertNotIn("target_selection", third.results[0].metrics)
        self.assertEqual(third.messages[0].target_message_id, "2-epicurus")

    def test_retrieval_uses_public_words_and_rejects_a_different_reading(self):
        runtime, second = self.start()
        actor, peer = DEFAULT_AGENTS
        context = AgentContext(QUESTION, actor, 3, "response", runtime.memory_access.inbox(actor),
                               question_peer_id=peer, target_message_id="1-epicurus")
        reading = second.results[0].reading
        query = runtime.retrieval_scope(actor, context, reading=reading).query
        self.assertEqual(query.focus, ArgumentRef("1-epicurus", "q1"))
        self.assertEqual(query.focus_text, context.inbox[0].argument.questions[0].text)
        with self.assertRaises(ValueError):
            runtime.retrieval_scope(actor, context, reading=replace(reading, message_id="2-epicurus"))
        with self.assertRaises(ValueError):
            replace(context, target_message_id="1-epictetus")
