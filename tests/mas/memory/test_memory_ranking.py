import json
import unittest
from dataclasses import replace

from symposion.mas.communication.context import AgentContext
from symposion.mas.communication.messages import DebateMessage
from symposion.mas.memory.context_budget import ContextBudget, pack_memory
from symposion.mas.memory.ownership import MemoryAccess, Ownership, RecordKind
from symposion.mas.memory.ranking import Match, select_memories
from symposion.mas.memory.records import ArgumentRef, MemoryRecord
from symposion.mas.memory.retrieval import build_scope
from symposion.mas.memory.shared import extract_shared_memories
from tests.fixtures.arguments import valid_argument


def publication(key, actor, thesis, question, *, target=None, endorse=False):
    graph = valid_argument()
    texts = {"t1": thesis, "q1": question}
    graph = replace(graph, nodes=tuple(replace(n, text=texts.get(n.id, n.text)) for n in graph.nodes))
    return DebateMessage(
        key, 2 if target else 1, actor, ("b" if actor == "a" else "a",),
        "objection" if target else "opening", graph.render(), argument=graph,
        passage_ids=graph.passage_ids, target_message_id=target,
        target_refs=("p1",) if target else (), endorsed_refs=("t1",) if endorse else (),
    )


class MemoryRankingTests(unittest.TestCase):
    def scope(self, *, question="Can virtue ensure happiness?", focus="Pain limits choice.",
              issues=("Pain?", "Pain limits choice?", "Virtue?", "Choice?"),
              claims=("Initial position.", "Other position."), reading=None):
        # Opaque IDs ensure publication rounds come from the committed messages.
        first = (publication("alpha", "a", claims[0], issues[0], endorse=True),
                 publication("beta", "b", claims[0], issues[1], endorse=True))
        second = (publication("gamma", "a", claims[1], issues[2], target="beta", endorse=True),
                  publication("delta", "b", focus, issues[3], target="alpha", endorse=True))
        previous = MemoryAccess("user", "debate", ("a", "b"), "decentralized", 2, first)
        current = replace(previous, next_round=3, completed=first + second)
        shared = extract_shared_memories(previous) + extract_shared_memories(current)
        private = ()
        if reading:
            owner = Ownership("user", "debate", 2, RecordKind.PEER_READING, "a", "b", ("beta",))
            private = (MemoryRecord("reading", owner, reading, (ArgumentRef("beta", "p1"),)),)
        context = AgentContext(question, "a", 3, "reply", current.inbox("a"))
        return build_scope(current, context, private, shared)

    def test_exact_pair_then_same_message_then_stronger_topical_overlap(self):
        scope = self.scope(claims=("Pain limits choice and virtue.", "Pain limits choice."))
        selection = select_memories(scope, top_k=3)
        exact, linked, topical = selection.history
        self.assertEqual([hit.match for hit in selection.history],
                         [Match.FOCUS, Match.MESSAGE, Match.TOPIC])
        self.assertEqual(exact.record.ownership.kind, RecordKind.AGREEMENT)
        self.assertEqual([s.sender_id for s in exact.sources], ["b", "a"])
        self.assertEqual(exact.source_round, 2)
        self.assertEqual(linked.record.text, "Choice?")
        self.assertEqual(topical.record.text, "Pain limits choice and virtue.")
        self.assertEqual((topical.focus_overlap, topical.question_overlap), (3, 1))
        self.assertIn(ArgumentRef("beta", "t1"), topical.record.refs)
        self.assertNotIn(scope.query.focus, topical.record.refs)
        self.assertEqual(select_memories(scope, top_k=1).history, (exact,))

    def test_same_message_recency_and_field_labels_alone_cannot_fill_slots(self):
        scope = self.scope(question="What is the reason for p1?", focus="How does wealth affect tax?",
                           reading="Thesis: Silence.\nReason: Uncertainty.\nQualifications: None.")
        self.assertEqual(select_memories(scope).history, ())
        for value in (-1, 0, True, 1.5):
            with self.subTest(value=value), self.assertRaises(ValueError):
                select_memories(scope, top_k=value)

    def test_chinese_overlap_ignores_fillers_and_does_not_reward_repetition(self):
        scope = self.scope(question="如果一个人拥有德性，是否可以幸福？", focus="能否承受痛苦？",
                           issues=("痛苦和德性？", "痛苦痛苦痛苦？", "德性与幸福？", "是否可以？"))
        hits = select_memories(scope, top_k=6).history
        self.assertEqual([h.record.text for h in hits], ["痛苦和德性？", "痛苦痛苦痛苦？", "德性与幸福？"])
        self.assertEqual([(h.focus_overlap, h.question_overlap) for h in hits], [(1, 1), (1, 0), (0, 2)])

    def test_reading_retains_attribution_conditions_and_original_publication_round(self):
        text = ("Thesis: PAIN.\nReason: A disease.\nQualifications: Only while lucid."
                "\nUncertainty: Severity unknown.")
        scope = self.scope(issues=("Unrelated?", "Unrelated?", "Pain?", "Unrelated?"), reading=text)
        recent, reading = select_memories(scope).history
        self.assertEqual(recent.source_round, 2)
        self.assertEqual(reading.source_round, 1)
        self.assertEqual(reading.sources[0].sender_id, "b")
        self.assertEqual(reading.record.ownership.round_id, 2)
        self.assertEqual(reading.record.ownership.author_id, "a")
        self.assertEqual(reading.record.refs, (ArgumentRef("beta", "p1"),))
        self.assertEqual(reading.record.text, text)
        self.assertNotIn("Only while lucid", repr(reading))

    def test_deduplication_precedes_limit_and_keeps_different_speakers_and_conditions(self):
        scope = self.scope(issues=("Pain?", "Pain?", "Pain?", "Pain only while lucid?"))
        hits = select_memories(scope).history
        self.assertEqual([(h.sources[0].sender_id, h.source_round, h.record.text) for h in hits],
                         [("b", 2, "Pain only while lucid?"), ("a", 2, "Pain?"), ("b", 1, "Pain?")])
        self.assertEqual(len(select_memories(scope, top_k=10).history), 3)

    def test_ties_and_order_are_stable_across_candidate_permutations(self):
        scope = self.scope(issues=("Pain?", "Pain?", "Unrelated?", "Unrelated?"))
        result = select_memories(scope)
        self.assertEqual([h.record.memory_id for h in result.history],
                         ["issue/alpha/q1", "issue/beta/q1"])
        reversed_scope = replace(scope, shared=scope.shared[::-1], sources=scope.sources[::-1])
        self.assertEqual(select_memories(reversed_scope), result)

    def test_trace_follows_deduplication_window_budget_and_history_limit(self):
        scope = self.scope(issues=("Pain?", "Virtue?", "Pain?", "Unrelated?"),
                           claims=("Pain and virtue", "Other position"),
                           reading="Pain limits choice " * 100)
        budget = ContextBudget(window_size=1, max_memory_chars=500, top_k=1)
        decisions = []
        packed = pack_memory(scope, budget, None, decisions=decisions)
        self.assertEqual(packed, pack_memory(scope, budget, None))
        self.assertEqual(len(decisions), len(scope.private) + len(scope.shared))
        self.assertEqual({d.outcome for d in decisions},
                         {"window", "included", "top_k", "budget", "duplicate", "no_match"})
        included, = (d for d in decisions if d.outcome == "included")
        skipped, = (d for d in decisions if d.outcome == "budget")
        self.assertGreater(skipped.chars, budget.max_memory_chars)
        self.assertLess(skipped.rank, included.rank)
        self.assertEqual(included.chars, len(packed))
        self.assertEqual(json.loads(packed)[0]["kind"], "agreement")
        self.assertEqual((included.match, included.focus_overlap, included.question_overlap), ("topic", 1, 1))
