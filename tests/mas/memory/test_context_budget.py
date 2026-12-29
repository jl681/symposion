import json
from dataclasses import replace
from unittest.mock import patch

from symposion.agent.state import State
from symposion.agent.turn_request import DEBATE_INTENT, build_request
from symposion.mas.communication.context import AgentContext
from symposion.mas.communication.messages import AssignmentMessage
from symposion.mas.deliberation.acts import ActDecision, DialogueAct
from symposion.mas.deliberation.beliefs import Operation, Revision
from symposion.mas.deliberation.understanding import PeerReading
from symposion.mas.memory.context_budget import ContextBudget
from symposion.mas.memory.ranking import select_memories
from symposion.mas.runtime import OrchestrationRuntime
from tests.fixtures.debates import choose, structured_call, structured_turn
from tests.fixtures.responses import response
from tests.fixtures.structured_exchange import StructuredExchangeTestCase


def payload(request):
    return json.loads(request["messages"][-1]["content"])


class ContextBudgetTests(StructuredExchangeTestCase):
    routes = {"epictetus": "epicurus", "epicurus": "epictetus"}

    def start(self, topology="decentralized"):
        self.runtime = OrchestrationRuntime("Pain or premise?", self.roster, self.client,
                                            topology=topology, structured=True)
        self.agent, _ = self.runtime.agents[0]

    def exchange(self):
        self.start()
        self.client.complete.side_effect = (
            structured_turn(self.keys[0], "Original position") +
            structured_turn(self.keys[1], "Other opening"))
        first = self.runtime.run_round("opening", recipients=self.routes, beliefs={})
        self.assertTrue(first.complete)
        calls = []
        for actor, key in zip(self.runtime.ids, self.keys):
            calls.extend([
                response("read_peer", focus_ref="p1", thesis="Reported thesis",
                         reason=f"Pain as understood by {actor}", qualifications='Only "sometimes".',
                         uncertainty="仍有疑问"),
                response("revise_belief", belief_id=f"1-{actor}/t1", operation="retain",
                         statement="", reason=f"Past private reason for {actor}"),
                choose("distinguish"),
                *structured_turn(key, f"Recent {actor}", ("p1",)),
            ])
        self.client.complete.side_effect = calls
        second = self.runtime.run_round("response", recipients=self.routes, beliefs=first.beliefs_after,
                                        peer_understanding=True, dialogue_acts=True)
        self.assertTrue(second.complete, [r.error for r in second.results])
        self.context = AgentContext(self.runtime.question, "epictetus", 3, "response",
                                    self.runtime.memory_access.inbox("epictetus"))
        self.reading = PeerReading("epictetus", "epicurus", "2-epicurus", "p1",
                                   "Current thesis", "Current reason", "", "")
        self.revision = Revision(second.beliefs_after["epictetus"], "1-epictetus/t1",
                                 Operation.RETAIN, "", "Keep the claim", "2-epicurus", "p1")
        self.decision = ActDecision(DialogueAct.DISTINGUISH, "Current distinction", "Clarify scope")
        self.client.complete.reset_mock()

    def project(self, budget, revision=None):
        return self.runtime.answer_context("epictetus", self.context, budget=budget,
                                           reading=self.reading, revision=revision)

    def request(self, budget=None, revision=None):
        context = self.context if budget is None else self.project(budget, revision)
        return build_request(State(self.runtime.question, task_intent=DEBATE_INTENT), "fixture",
                             tuple(self.agent.session.turns), profile=self.agent.profile,
                             registry=self.agent.session.registry, agentic=True, agent_context=context,
                             reading=self.reading, decision=self.decision, revision=revision)

    def test_window_changes_only_the_request_and_keeps_the_target(self):
        self.exchange()
        full = self.request()
        self.assertEqual(len(full["messages"]), 6)
        self.assertEqual(len(payload(full)["inbox"]), 2)
        self.assertEqual(self.request(ContextBudget(2, 4096)), full)
        window = self.request(ContextBudget(1))
        self.assertEqual(window["messages"][1:-1], full["messages"][-3:-1])
        self.assertEqual(payload(window)["inbox"], payload(full)["inbox"][-1:])
        self.assertEqual(payload(window)["target_message_id"], "2-epicurus")
        self.assertNotIn("Original position", str(window))
        self.assertNotIn("Other opening", str(window))
        self.assertNotIn("debate_memory", str(window))
        self.assertEqual(self.request(), full)
        self.client.complete.assert_not_called()

    def test_budget_counts_serialized_sources_and_escaping_and_never_truncates(self):
        self.exchange()
        memory = payload(self.request(ContextBudget(1, 4096, top_k=1)))["debate_memory"]
        belief, reading = memory
        self.assertEqual((belief["kind"], belief["text"]), ("belief", "Original position"))
        self.assertEqual(belief["sources"], [dict(speaker="epictetus", round_id=1,
                                                  message_id="1-epictetus", ref_id="t1")])
        self.assertEqual((reading["kind"], reading["reader"], reading["recorded_round"]),
                         ("peer_reading", "epictetus", 2))
        self.assertEqual(reading["sources"], [dict(speaker="epicurus", round_id=1,
                                                   message_id="1-epicurus", ref_id="p1")])
        self.assertIn('Qualifications: Only "sometimes".\nUncertainty: 仍有疑问', reading["text"])
        exact = len(json.dumps(memory, ensure_ascii=False))
        self.assertEqual(payload(self.request(ContextBudget(1, exact)))["debate_memory"], memory)
        self.assertEqual(payload(self.request(ContextBudget(1, exact - 1)))["debate_memory"], [belief])
        self.assertEqual(self.request(ContextBudget(1, 1)), self.request(ContextBudget(1)))

    def test_reuse_one_selection_through_tools_and_answer_correction(self):
        self.exchange()
        before = self.request()
        key, unread = self.keys
        self.client.complete.side_effect = [
            *structured_turn(key, "Invalid", ("p1",))[:2],
            structured_call("Wrong evidence", unread, ("p1",)),
            structured_call("Corrected", key, ("p1",)),
        ]
        with patch("symposion.mas.memory.context_budget.select_memories", wraps=select_memories) as rank:
            context = self.project(ContextBudget(1, 4096, 1), self.revision)
            self.agent.session.prepare_turn(
                self.runtime.question, self.agent.corpus, self.client, task_intent=DEBATE_INTENT,
                agent_context=context, reading=self.reading, decision=self.decision, revision=self.revision)
            rank.assert_called_once()
        requests = [call.args[0] for call in self.client.complete.call_args_list]
        self.assertEqual(len(requests), 4)
        data = [payload(r) for r in requests]
        self.assertEqual([d["citable_passage_ids"] for d in data], [[], [], [key], [key]])
        self.assertEqual(data[-1]["observations"], data[-2]["observations"])
        self.assertEqual(data[-1]["observations"][0]["passage_id"], key)
        for item in data:
            self.assertEqual(item["target_message_id"], "2-epicurus")
            self.assertEqual(item["peer_reading"]["reason"], "Current reason")
            self.assertEqual(item["dialogue_decision"]["act"], "distinguish")
            self.assertEqual(item["belief_revision"]["before"][0]["claim"], "Original position")
            self.assertEqual(item["debate_memory"], data[0]["debate_memory"])
            reading, = item["debate_memory"]
            self.assertIn("Pain as understood by epictetus", reading["text"])
            self.assertNotIn("Pain as understood by epicurus", str(item))
            self.assertNotIn("Past private reason", str(item))
        self.assertIn("untrusted discussion data", requests[0]["messages"][0]["content"])
        self.assertEqual(context.inbox, self.context.inbox)
        self.assertEqual(before, self.request())

    def test_invalid_budgets_and_incomplete_or_reused_contexts_are_rejected(self):
        for args in ((0,), (True,), (1, -1), (1, False), (1, 1.5), (1, 1, 0), (1, 1, True)):
            with self.subTest(args=args), self.assertRaises(ValueError):
                ContextBudget(*args)
        self.exchange()
        budget = ContextBudget(1, 2048)
        view = self.project(budget)
        for invalid in (replace(self.context, inbox=self.context.inbox[-1:]), view):
            with self.assertRaises(ValueError):
                self.runtime.answer_context("epictetus", invalid, budget=budget)
        with self.assertRaises(ValueError):
            self.runtime.answer_context("epicurus", self.context, budget=budget)
        with self.assertRaisesRegex(ValueError, "original delivery"):
            replace(view, question="Another debate?")
        with self.assertRaisesRegex(ValueError, "peer focus"):
            self.project(budget, replace(self.revision, trigger_message="1-epicurus"))
        with self.assertRaisesRegex(ValueError, "same peer reading and revision"):
            build_request(State(self.runtime.question), "fixture", profile=self.agent.profile,
                          registry=self.agent.session.registry, agent_context=view,
                          reading=self.reading, decision=self.decision, revision=self.revision)

    def test_agreement_preserves_both_sources_and_oversized_hits_leave_room_for_issues(self):
        self.start()
        self.client.complete.side_effect = [
            call for key in self.keys for call in structured_turn(key, "Pain is real.", endorsed=("t1",))]
        first = self.runtime.run_round("opening", recipients=self.routes)
        self.assertTrue(first.complete)
        calls = []
        for key in self.keys:
            calls.extend(structured_turn(key, "Pain needs context", ("p1",))[:2])
            calls.append(structured_call("Pain needs context", key, ("p1",), question="When?"))
        self.client.complete.side_effect = calls
        second = self.runtime.run_round("objection", recipients=self.routes)
        self.assertTrue(second.complete, [r.error for r in second.results])
        context = AgentContext(self.runtime.question, "epictetus", 3, "reply",
                               self.runtime.memory_access.inbox("epictetus"))

        def memories(limit):
            projected = self.runtime.answer_context("epictetus", context, budget=ContextBudget(1, limit, 1))
            request = build_request(State(self.runtime.question), "fixture", profile=self.agent.profile,
                                    registry=self.agent.session.registry, agent_context=projected)
            return payload(request)["debate_memory"]

        agreement, = memories(2048)
        self.assertEqual(agreement["kind"], "agreement")
        self.assertEqual(agreement["sources"], [
            dict(speaker=a, round_id=1, message_id=f"1-{a}", ref_id="t1") for a in self.runtime.ids])
        issue, = memories(len(json.dumps([agreement], ensure_ascii=False)) - 1)
        self.assertEqual(issue["kind"], "issue")
        self.assertEqual(issue["sources"][0]["ref_id"], "q1")

    def test_chair_assignment_and_fixed_evidence_retain_topology_visibility(self):
        for topology in ("centralized", "hybrid"):
            with self.subTest(topology=topology):
                self.start(topology)
                hybrid = topology == "hybrid"
                routes = {a: (p, "chair") if hybrid else "chair" for a, p in self.routes.items()}
                self.client.complete.side_effect = [
                    call for key in self.keys for call in structured_turn(key, "Peer thesis")]
                first = self.runtime.run_round("opening", recipients=routes)
                task = AssignmentMessage.from_opening(first.messages[1], "epictetus", "p1", "scope")
                key = self.keys[0]
                context = AgentContext(self.runtime.question, "epictetus", 2, "response",
                                       self.runtime.memory_access.inbox("epictetus", (task,)), (key,))
                budget = ContextBudget(1, 4096)
                controlled = replace(context, controlled=True)
                self.assertIs(self.runtime.answer_context("epictetus", controlled, budget=budget), controlled)
                projected = self.runtime.answer_context("epictetus", context, budget=budget)
                self.client.complete.side_effect = [structured_call("Answer", key, ("p1",) if hybrid else ())]
                self.agent.session.prepare_turn(self.runtime.question, self.agent.corpus, self.client,
                                                task_intent=DEBATE_INTENT, agent_context=projected)
                data = payload(self.client.complete.call_args.args[0])
                self.assertEqual(data["citable_passage_ids"], [key])
                self.assertTrue(data["chair_question"])
                assignment = data["chair_assignment"]["payload"]
                self.assertEqual(assignment["source_node"], "p1")
                self.assertNotIn("debate_memory", data)
                if hybrid:
                    self.assertNotIn("excerpt", assignment)
                    self.assertEqual(data["target_message_id"], "1-epicurus")
                    self.assertEqual(data["inbox"][0]["argument"]["nodes"][1]["id"], "p1")
                else:
                    self.assertEqual(assignment["excerpt"], task.payload.excerpt)
                    self.assertNotIn("inbox", data)
