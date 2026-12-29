import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import asdict, replace
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock

from symposion.domain.profile import EPICTETUS_PROFILE, EPICURUS_PROFILE
from tests.fixtures.model import debate as run_debate_cli
from symposion.knowledge.corpus import Corpus
from symposion.mas.communication.messages import DebateMessage
from symposion.mas.deliberation.beliefs import initialize
from symposion.mas.runtime import Participant
from symposion.mas.topology.decentralized import run_decentralized
from symposion.paths import PACKAGE
from tests.fixtures.debates import choose, structured_call, structured_turn, summary
from tests.fixtures.responses import response


def proposal(agent, op, text=""):
    return response("revise_belief", belief_id=f"1-{agent}/t1", operation=op,
                    statement=text, reason=f"secret-{agent}")


def repair(key, text):
    call = structured_call(text, key, ("p1",))
    args = json.loads(call["choices"][0]["message"]["tool_calls"][0]["function"]["arguments"])
    return response("answer", nodes=args["argument"]["nodes"],
                    warrant="Evidence supports the qualification.", target_refs=["p1"])


class BeliefTests(unittest.TestCase):
    def setUp(self):
        self.client = Mock(model="fixture")
        self.roster = [Participant(p, Corpus(PACKAGE / "data" / p.agent_id))
                       for p in (EPICTETUS_PROFILE, EPICURUS_PROFILE)]
        self.a, self.b = [p.corpus.search("pain")[0].id for p in self.roster]
        self.openings = structured_turn(self.a, "Always") + structured_turn(self.b, "Never")
        for stream in (redirect_stdout(StringIO()), redirect_stderr(StringIO())):
            stream.__enter__()
            self.addCleanup(stream.__exit__, None, None, None)

    def debate(self, turns, on_event=None):
        self.client.complete.side_effect = self.openings + turns
        return run_decentralized("Pain?", self.roster, self.client, structured=True,
                                 peer_understanding=True, dialogue_acts=True, belief_revision=True,
                                 on_event=on_event)

    def turn(self, key, op, text="", public=None):
        author = "epictetus" if key == self.a else "epicurus"
        return [summary(), proposal(author, op, text), choose("distinguish")] + structured_turn(
            key, public or text or "I stand by my position", ("p1",))

    def test_private_updates_feed_next_turn_and_survive_answer_repair(self):
        observed = []
        events = self.debate(
            self.turn(self.a, "narrow", "Only if lucid", "Missing change")
            + [repair(self.a, "$revision")]
            + self.turn(self.b, "retain")
            + self.turn(self.a, "clarify", "Lucidity means capacity for choice")
            + self.turn(self.b, "replace", "Sometimes"), on_event=observed.append)
        self.assertEqual([(e.round_id, e.agent_id) for e in observed if e.event == "belief.revised"],
                         [(2, "epictetus"), (3, "epictetus"), (3, "epicurus")])
        self.assertEqual(sum(e.event == "answer.retry" for e in observed), 1)
        self.assertNotIn("secret-", str(observed))
        self.assertEqual(len(events), 6)
        self.assertEqual(self.client.complete.call_count, 31)
        old, = events[0].beliefs_after
        self.assertEqual(old.claim, "Always")
        changed, = events[2].beliefs_after
        self.assertEqual(changed.id, old.id)
        self.assertEqual(changed.claim, "Only if lucid")
        self.assertNotIn("$revision", events[2].message.body)
        retry = self.client.complete.call_args_list[12].args[0]
        fields = retry["tools"][0]["function"]["parameters"]["properties"]
        self.assertEqual(set(fields), {"nodes", "warrant", "target_refs", "endorsed_refs"})
        self.assertEqual(events[2].message.argument.inferences[0].premises, ("p1",))
        self.assertEqual(changed.source_message, "2-epictetus")
        self.assertEqual(events[2].result.metrics["correction_count"], 1)
        self.assertEqual(events[2].result.metrics["belief_revision"]["llm_calls"], 1)
        self.assertEqual(events[3].beliefs_after, events[1].beliefs_after)
        self.assertEqual(events[4].result.revision.before, (changed,))
        self.assertEqual(events[5].beliefs_after[0].claim, "Sometimes")
        calls = self.client.complete.call_args_list
        self.assertIn("Only if lucid", str(calls[20].args[0]["messages"]))
        for i in (8, 9, 10, 11, 12):
            payload = json.loads(calls[i].args[0]["messages"][-1]["content"])
            self.assertEqual(payload["belief_revision"]["statement"], "Only if lucid")
        for event in events:
            self.assertNotIn("secret-", str(asdict(event.message)))
        self.assertNotIn("secret-epictetus", str(calls[13:19]))
        with self.assertRaises(ValueError):
            events[2].result.revision.apply((changed,), events[2].message)

    def test_retraction_disables_future_proposals_when_no_active_claim_remains(self):
        events = self.debate(
            self.turn(self.a, "retract", "I withdraw my claim")
            + self.turn(self.b, "retain")
            + [summary(), choose("object")] + structured_turn(self.a, "Still open", ("p1",))
            + self.turn(self.b, "retain"))
        self.assertFalse(events[4].beliefs_after[0].active)
        self.assertIsNone(events[4].result.revision.operation)
        self.assertEqual(events[4].result.metrics["belief_revision"]["llm_calls"], 0)

    def test_peer_id_and_unchanged_replacement_rejected_without_partial_commit(self):
        events = self.debate(self.turn(self.a, "replace", "Sometimes") + [
            summary(), proposal("epictetus", "retain"), proposal("epicurus", "replace", "Never")])
        self.assertEqual(len(events), 4)
        self.assertIsNotNone(events[2].message)
        self.assertIsNone(events[2].beliefs_after)
        self.assertIsNone(events[3].beliefs_after)
        self.assertEqual(events[3].result.metrics["belief_revision"]["llm_calls"], 2)
        self.assertIsNone(events[3].result.decision)

    def test_revision_reference_cannot_replace_missing_evidence(self):
        bad = repair(self.a, "$revision")
        fn = bad["choices"][0]["message"]["tool_calls"][0]["function"]
        args = json.loads(fn["arguments"])
        args["nodes"] = [n for n in args["nodes"] if n["role"] != "premise"]
        fn["arguments"] = json.dumps(args)
        events = self.debate(self.turn(self.a, "clarify", "Only if lucid", "Other")
                             + [bad] + self.turn(self.b, "retain"))
        self.assertIn("requires a premise", events[2].result.error)
        self.assertIsNone(events[2].beliefs_after)
        self.assertIsNone(events[3].beliefs_after)

    def test_public_mismatch_twice_aborts_round(self):
        events = self.debate(self.turn(self.a, "replace", "Sometimes", "Other")
                             + [repair(self.a, "Other")]
                             + self.turn(self.b, "retain"))
        self.assertIn("belief_revision.statement", events[2].result.error)
        self.assertIsNone(events[3].beliefs_after)

    def test_retain_cannot_announce_a_replacement(self):
        first = self.turn(self.a, "retain")
        first.insert(2, choose("revise"))
        events = self.debate(first + self.turn(self.b, "retain")
                             + self.turn(self.a, "retain") + self.turn(self.b, "retain"))
        self.assertEqual(events[2].result.metrics["dialogue_act"]["llm_calls"], 2)
        self.assertEqual(events[2].message.act, "distinguish")
        self.assertEqual(events[2].beliefs_after, events[0].beliefs_after)

    def test_cli_and_opening_roles(self):
        with self.assertRaises(SystemExit):
            run_debate_cli(["debate", "--belief-revision"])
        with TemporaryDirectory() as folder:
            path = Path(folder) / "preview.jsonl"
            run_debate_cli(["debate", "--topology", "decentralized", "--structured-arguments",
                  "--peer-understanding", "--dialogue-acts", "--belief-revision",
                  "--transcript", str(path)])
            rows = [json.loads(line) for line in path.read_text().splitlines()]
        self.assertEqual(len(rows), 6)
        self.assertEqual(rows[2]["result"]["revision"]["before"], rows[0]["beliefs_after"])
        message = DebateMessage(**rows[0]["message"])
        graph = message.argument
        nodes = tuple(replace(n, role="assumption", basis="interpretation")
                      if n.role == "premise" else n for n in graph.nodes)
        graph = replace(graph, nodes=nodes)
        updated = replace(message, argument=graph, body=graph.render())
        self.assertEqual({b.role for b in initialize(updated)}, {"thesis", "assumption"})
