"""Check speaker requests at the shared runner boundary, including SQLite restarts."""

import json
from contextlib import closing
from dataclasses import asdict
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from symposion.mas.memory.ranking import select_memories
from symposion.mas.persistence.checkpoint import RoundCheckpoint
from symposion.mas.persistence.storage import DebateStore, StoredParticipant
from symposion.mas.runner import execute_debate
from symposion.web.sessions import inspect_retrieval
from tests.fixtures.debates import choose, structured_call, structured_turn, summary
from tests.fixtures.responses import response
from tests.fixtures.structured_exchange import StructuredExchangeTestCase


def payload(request):
    return json.loads(request["messages"][-1]["content"])


class DebateContextTests(StructuredExchangeTestCase):
    actors = ("epictetus", "epicurus")

    def setUp(self):
        super().setUp()
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = DebateStore(Path(tmp.name) / "debates.db", "alice")
        self.events = []

    def options(self, topology, **memory):
        exchange = topology == "decentralized"
        return dict(live=True, structured_arguments=True, matched_rounds=not exchange,
                    peer_understanding=exchange, dialogue_acts=exchange, belief_revision=exchange,
                    dynamic_termination=False, min_rounds=None, max_rounds=None, **memory)

    def calls(self, topology):
        calls = [call for actor, key in zip(self.actors, self.keys)
                 for call in structured_turn(key, f"Opening by {actor}")]
        if topology != "decentralized":
            if topology != "independent":
                calls.append(response("assign_challenges", reason="Private chair rationale",
                                      epictetus=dict(node="p1", challenge="scope"),
                                      epicurus=dict(node="p1", challenge="counterexample")))
            for actor, key in zip(self.actors, self.keys):
                refs = ("p1",) if topology == "hybrid" else ()
                calls.extend(structured_turn(key, f"Response by {actor}", refs))
            return calls
        for n in (2, 3):
            for actor, key in zip(self.actors, self.keys):
                calls.extend([
                    summary(reason=f"Pain reading {n} by {actor}"),
                    response("revise_belief", belief_id=f"1-{actor}/t1", operation="retain",
                             statement="", reason=f"Retained in round {n}"),
                    choose("distinguish"),
                    *structured_turn(key, f"Response {n} by {actor}", ("p1",)),
                ])
                if n == 3 and actor == "epictetus":
                    calls.insert(-1, structured_call("Wrong citation", self.keys[1], ("p1",)))
        return calls

    def execute(self, topology, options, calls, **kwargs):
        self.client.complete.reset_mock()
        self.client.complete.side_effect = calls
        result = execute_debate("Pain?", self.roster, self.client, topology, options,
                                on_event=self.events.append, **kwargs)
        requests = [call.args[0] for call in self.client.complete.call_args_list]
        self.assertEqual(len(requests), len(calls))
        return result, requests

    def test_only_speaker_answers_change_and_correction_keeps_the_selection(self):
        topology = "decentralized"
        full, baseline = self.execute(topology, self.options(topology), self.calls(topology))
        with patch("symposion.mas.memory.context_budget.select_memories", wraps=select_memories) as rank:
            _, window = self.execute(topology, self.options(topology, memory="window"), self.calls(topology))
            rank.assert_not_called()
            recalled, requests = self.execute(
                topology, self.options(topology, memory="recall", memory_top_k=1), self.calls(topology))
            self.assertEqual(rank.call_count, 2)

        self.assertEqual(len(requests), 31)
        self.assertEqual([e.message for e in recalled], [e.message for e in full])
        self.assertEqual([e.inbox_ids for e in recalled], [e.inbox_ids for e in full])
        self.assertEqual(recalled[-1].inbox_ids, ("1-epictetus", "2-epictetus"))
        self.assertTrue(recalled[-2].result.metrics["recovered"])
        self.assertTrue(all("context" not in e.result.metrics for e in full))
        self.assertNotIn("Pain reading", str(self.events))
        self.assertNotIn("debate_memory", str(self.events))

        changed = []
        for i, (original, recent, current) in enumerate(zip(baseline, window, requests, strict=True)):
            if original == current:
                self.assertEqual(recent, original)
                continue
            changed.append(i)
            data = payload(current)
            memory = data.pop("debate_memory")
            self.assertEqual(payload(recent), data)
            self.assertEqual(current["messages"][1:-1], original["messages"][-3:-1])
            self.assertEqual(data["inbox"], payload(original)["inbox"][-1:])
            self.assertEqual(data["round_id"], 3)
            reader = data["peer_reading"]["reader_id"]
            self.assertEqual(data["belief_revision"]["before"][0]["claim"], f"Opening by {reader}")
            previous, = memory
            self.assertEqual(previous["reader"], reader)
            self.assertIn(f"Pain reading 2 by {reader}", previous["text"])
            self.assertEqual(previous["sources"][0]["message_id"], "1-" + data["peer_reading"]["sender_id"])
            stats = recalled[-2 + self.actors.index(reader)].result.metrics["context"]
            self.assertEqual(stats["memory_chars"], len(json.dumps(memory, ensure_ascii=False)))
        # The first three calls per response are private reading, revision and act selection.
        self.assertEqual(changed, [21, 22, 23, 24, 28, 29, 30])
        self.assertEqual(payload(requests[23]), payload(requests[24]))

    def test_trace_matches_the_answer_and_retry_without_exposing_the_reading_reason(self):
        topology = "decentralized"
        config = self.options(topology, memory="recall", memory_top_k=1)
        roster = tuple(StoredParticipant(p.profile, p.profile.agent_id) for p in self.roster)
        saved = self.store.create("trace", "Pain?", topology, roster, config=config)
        results, requests = self.execute(topology, config, self.calls(topology),
                                         checkpoint=RoundCheckpoint(self.store, saved.name))
        with patch("symposion.mas.memory.context_budget.select_memories", side_effect=AssertionError):
            report = inspect_retrieval(self.store, saved.debate_id, 3, "epictetus")
        self.assertTrue(report["recall_ran"])
        self.assertFalse(report["scripted"])
        item, = (r for r in report["candidates"] if r["outcome"] == "included")
        self.assertEqual(item["kind"], "peer_reading")
        for call in requests[21:25]:
            memory = payload(call)["debate_memory"]
            self.assertEqual(item["chars"], len(json.dumps(memory, ensure_ascii=False)))
            self.assertEqual(item["chars"], report["memory_chars"])
            self.assertIn(item["text"], memory[0]["text"])
            self.assertIn("Pain reading 2 by epictetus", memory[0]["text"])
            self.assertEqual(item["sources"][0]["message_id"], memory[0]["sources"][0]["message_id"])
        self.assertNotIn("Pain reading", str(report))
        self.assertNotIn("retrieval_trace", str(asdict(results[-2])))
        self.assertNotIn("focus_overlap", str(self.events))

    def test_progress_assessment_retains_full_public_history_only(self):
        topology = "decentralized"
        options = self.options(topology, memory="recall")
        options.update(dynamic_termination=True, min_rounds=3, max_rounds=4)
        calls = self.calls(topology)
        changes = [dict(kind="clarification", ref=f"3-{actor}/t1", summary="Shared scope")
                   for actor in self.actors]
        calls.append(response("assess_progress", relation="agreement", reason="Public agreement",
                              question_refs=[], changes=changes, unresolved_issues=[], question_for_user=""))
        events, requests = self.execute(topology, options, calls)
        self.assertEqual(events[-1].termination.stop_reason, "consensus")
        self.assertIn("debate_memory", payload(requests[-2]))
        assessment = payload(requests[-1])
        self.assertEqual([m["id"] for m in assessment["messages"]], [e.message.id for e in events])
        for private in ("Pain reading", "Retained in round", "debate_memory", "private-distinguish"):
            self.assertNotIn(private, str(assessment))

    def test_resume_rebuilds_identical_requests_after_last_committed_round(self):
        for topology in ("independent", "centralized", "hybrid", "decentralized"):
            with self.subTest(topology=topology):
                config = self.options(topology, memory="recall", window_size=1,
                                      max_memory_chars=1500, memory_top_k=2)
                _, uninterrupted = self.execute(topology, config, self.calls(topology))
                roster = tuple(StoredParticipant(p.profile, p.profile.agent_id) for p in self.roster)
                self.store.create(topology, "Pain?", topology, roster, config=config)
                checkpoint = RoundCheckpoint(self.store, topology)
                commit = checkpoint.commit
                stop = 2 if topology == "decentralized" else 1

                def interrupt(*args):
                    commit(*args)
                    if args[0].contexts[0].round_id == stop:
                        raise RuntimeError("Stopped after commit")

                with patch.object(checkpoint, "commit", side_effect=interrupt):
                    with self.assertRaisesRegex(RuntimeError, "Stopped after commit"):
                        self.execute(topology, config, self.calls(topology), checkpoint=checkpoint)
                prefix = [call.args[0] for call in self.client.complete.call_args_list]
                # Simulate a session saved before the Inspector captured retrieval decisions.
                debate_id = checkpoint.debate.debate_id
                with closing(self.store._connect()) as db, db:
                    db.execute("""UPDATE debate_turns
                                  SET payload=json_remove(payload, '$.payload.retrieval_trace')
                                  WHERE debate_id=?""", (debate_id,))
                checkpoint = RoundCheckpoint(self.store, topology)
                with self.assertRaisesRegex(ValueError, "Context budget"):
                    self.execute(topology, self.options(topology), [], checkpoint=checkpoint, resume=True)
                self.client.complete.assert_not_called()
                _, suffix = self.execute(topology, config, self.calls(topology)[len(prefix):],
                                         checkpoint=checkpoint, resume=True)
                self.assertEqual(prefix + suffix, uninterrupted)
                self.assertEqual(self.store.load(topology).status, "completed")
                self.execute(topology, config, [], checkpoint=RoundCheckpoint(self.store, topology), resume=True)
                old = inspect_retrieval(self.store, debate_id, stop, "epictetus")
                self.assertEqual(old["status"], "missing")
                new = inspect_retrieval(self.store, debate_id, stop + 1, "epictetus")
                self.assertEqual(new["status"], "recorded")
                self.assertEqual(new["recall_ran"], topology == "decentralized")

                if topology == "decentralized":
                    self.assertIn("debate_memory", payload(suffix[-1]))
                    continue
                # Two-round runs fit completely in a one-round window.
                _, baseline = self.execute(topology, self.options(topology), self.calls(topology))
                self.assertEqual(uninterrupted, baseline)
                data = payload(suffix[-1])
                self.assertNotIn("debate_memory", data)
                self.assertEqual("inbox" in data, topology == "hybrid")
                self.assertEqual("chair_assignment" in data, topology != "independent")
                self.assertNotIn("Private chair rationale", str(suffix[-1]))
                if topology != "hybrid":
                    self.assertNotIn("Opening by epictetus", str(suffix[-1]))
