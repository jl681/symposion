import json
import sqlite3
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory

from symposion.mas.communication.context import AgentContext
from symposion.mas.config import DEFAULT_AGENTS, QUESTION, DebateConfig
from symposion.mas.memory.ownership import MemoryAccess
from symposion.mas.memory.records import ArgumentRef
from symposion.mas.memory.retrieval import build_scope
from symposion.mas.persistence.checkpoint import RoundCheckpoint
from symposion.mas.persistence.restoration import private_history, private_snapshot, question_snapshot
from symposion.mas.persistence.storage import DebateStore, StoredParticipant
from symposion.mas.runner import run_configured
from symposion.mas.runtime import OrchestrationRuntime
from tests.fixtures.debates import summary
from tests.fixtures.questions import focus_question, revisit_opening
from tests.fixtures.response_failures import REVISION, scripted_response
from tests.fixtures.structured_exchange import StructuredExchangeTestCase


class QuestionFocusCheckpointTests(StructuredExchangeTestCase):
    def setUp(self):
        super().setUp()
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = DebateStore(Path(tmp.name) / "debates.db", "alice")
        self.config = DebateConfig.for_launch(QUESTION, DEFAULT_AGENTS, dict(live=True, memory="recall"))
        roster = tuple(StoredParticipant(p.profile, str(p.corpus.directory)) for p in self.roster)
        self.store.create("pain", QUESTION, self.config.topology, roster,
                          config=self.config.options(self.client.model))
        self.client.complete.side_effect = focus_question

    def debate(self, *, resume=False, on_event=None):
        checkpoint = RoundCheckpoint(self.store, "pain")
        config = DebateConfig.from_saved(checkpoint.debate) if resume else self.config
        return run_configured(config, self.roster, self.client, checkpoint=checkpoint,
                              resume=resume, on_event=on_event)

    def runtime(self, *, resume=False, explicit=False):
        options = {"question_addressing": True}
        if explicit:
            options["explicit_targets"] = True
        return OrchestrationRuntime(
            QUESTION, self.roster, self.client, topology=self.config.topology, structured=True,
            exchange_options=options, context_budget=self.config.context_budget,
            checkpoint=RoundCheckpoint(self.store, "pain"), resume=resume)

    def test_first_pass_binding_commits_and_restores_the_resolved_public_claim(self):
        self.client.complete.side_effect = scripted_response(self.keys[0])
        events = self.debate()
        self.assertEqual(len(events), 6)
        event = events[2]
        self.assertTrue(event.result.metrics["first_pass_valid"])
        self.assertEqual(event.result.metrics["correction_count"], 0)
        self.assertEqual((event.message.target_message_id, event.message.target_refs), ("1-epicurus", ("p1",)))
        self.assertEqual(event.message.endorsed_refs, ("t1",))
        self.assertEqual(event.message.argument.thesis.text, REVISION)
        self.assertNotIn("$revision", event.message.body)
        self.assertNotIn(event.result.revision.reason, event.message.body)
        changed, = event.beliefs_after
        self.assertEqual((changed.claim, changed.source_message, changed.source_ref),
                         (REVISION, event.message.id, "t1"))
        self.client.complete.reset_mock()
        self.assertEqual(self.debate(resume=True), events)
        self.client.complete.assert_not_called()

    def test_targeted_support_repair_commits_once_and_resumes_without_another_call(self):
        self.client.complete.side_effect = scripted_response(self.keys[0], "graph")
        events = self.debate()
        self.assertEqual(len(events), 6)
        event = events[2]
        metrics = event.result.metrics
        self.assertEqual((metrics["correction_count"], metrics["correction_scope"]), (1, "support"))
        self.assertEqual(metrics["actions"], ["search", "read", "answer"])
        self.assertEqual((metrics["first_pass_valid"], metrics["recovered"]), (False, True))
        self.assertEqual(event.message.endorsed_refs, ("t1",))
        self.assertEqual(event.message.argument.inferences[0].premises, ("p1",))
        changed, = event.beliefs_after
        self.assertEqual((changed.claim, changed.source_message, changed.source_ref),
                         (REVISION, event.message.id, "t1"))
        self.client.complete.reset_mock()
        self.assertEqual(self.debate(resume=True), events)
        self.client.complete.assert_not_called()

    def test_batch_endorsement_repair_publishes_only_the_confirmed_claim_and_resumes(self):
        self.client.complete.side_effect = scripted_response(self.keys[0], "missing_endorsements")
        events = self.debate()
        event = events[2]
        self.assertEqual(event.result.metrics["correction_scope"], "endorsements")
        self.assertEqual(event.result.metrics["correction_count"], 1)
        self.assertEqual(event.message.endorsed_refs, ("t1",))
        self.assertEqual(event.message.target_refs, ("p1",))
        changed, = event.beliefs_after
        self.assertEqual((changed.claim, changed.source_ref), (REVISION, "t1"))
        self.client.complete.reset_mock()
        self.assertEqual(self.debate(resume=True), events)
        self.client.complete.assert_not_called()

    def test_retrieval_recovery_and_support_repair_publish_one_revision_and_resume(self):
        self.client.complete.side_effect = scripted_response(self.keys[0], "repeated_read", "repair_support")
        observed = []
        events = self.debate(on_event=observed.append)
        event = events[2]
        self.assertEqual(event.result.metrics["retrieval_recovery"], "repeated_read")
        self.assertEqual(event.result.metrics["correction_scope"], "support")
        self.assertEqual(event.message.argument.thesis.text, REVISION)
        changed, = event.beliefs_after
        self.assertEqual((changed.claim, changed.source_message), (REVISION, event.message.id))
        turn = [e for e in observed if e.round_id == 2 and e.agent_id == "epictetus"]
        self.assertEqual([e.code for e in turn if e.event == "decision.rejected"],
                         ["repeated_search", "repeated_read"])
        self.assertEqual(sum(e.event == "answer.retry" for e in turn), 1)
        self.assertEqual([e.tool for e in turn if e.event == "tool.started"], ["search", "read", "answer"])
        self.client.complete.reset_mock()
        self.assertEqual(self.debate(resume=True), events)
        self.client.complete.assert_not_called()

    def test_peer_and_restored_belief_can_reference_a_generated_intermediate_id(self):
        respond = scripted_response(self.keys[0])

        def intermediate(request):
            context = json.loads(request["messages"][-1]["content"])
            if context.get("message_id") == "2-epictetus" and "argument" in context:
                graph = context["argument"]
                self.assertEqual([s["id"] for s in graph["inferences"]], ["i1", "i2"])
                self.assertNotIn("support", graph["nodes"][0])
                return summary("p2")
            raw = respond(request)
            call = raw["choices"][0]["message"]["tool_calls"][0]["function"]
            if call["name"] == "answer" and context.get("belief_revision", {}).get("statement") == REVISION:
                args = json.loads(call["arguments"])
                claim = args["draft"][1]
                claim["role"] = "premise"
                args["draft"].insert(2, dict(claim, role="thesis", endorse=False, text="The conclusion is conditional.",
                                             support=[dict(premises=[2], warrant="Choice must remain possible.")]))
                call["arguments"] = json.dumps(args)
            return raw

        self.client.complete.side_effect = intermediate
        events = self.debate()
        self.assertEqual(len(events), 6)
        self.assertEqual(events[2].message.endorsed_refs, ("p2",))
        self.assertEqual(events[2].beliefs_after[0].source_ref, "p2")
        self.assertEqual(events[2].beliefs_after[0].claim, REVISION)
        self.assertEqual(events[5].message.target_message_id, "2-epictetus")
        self.assertEqual(events[5].message.target_refs, ("p2",))
        self.client.complete.reset_mock()
        self.assertEqual(self.debate(resume=True), events)
        self.client.complete.assert_not_called()

    def test_failed_partner_excludes_both_a_staged_reply_and_a_private_decision(self):
        runtime = self.runtime(explicit=True)
        routes = dict(zip(DEFAULT_AGENTS, reversed(DEFAULT_AGENTS)))
        runtime.run_round("opening", recipients=routes)
        before = runtime.question_threads_for("epictetus")
        candidates = runtime.target_candidates_for("epicurus")
        self.assertEqual([m.message_id for m in candidates], ["1-epictetus"])

        def fail_second_response(request):
            context = json.loads(request["messages"][-1]["content"])
            if context.get("peer_reading", {}).get("reader_id") == "epicurus":
                raise OSError("offline")
            return focus_question(request)

        self.client.complete.side_effect = fail_second_response
        batch = runtime.run_round("response", recipients=routes, peer_understanding=True, dialogue_acts=True)
        self.assertFalse(batch.complete)
        self.assertEqual(batch.target_selections, {})
        self.assertEqual(batch.messages[0].target_refs, ("q1",))
        self.assertEqual(batch.results[1].decision.act.value, "answer_question")
        self.assertEqual({t.status for t in before}, {"unanswered"})
        self.assertEqual(runtime.question_threads_for("epictetus"), before)
        self.assertEqual(runtime.target_candidates_for("epicurus"), candidates)
        self.client.complete.reset_mock()
        restored = self.runtime(resume=True, explicit=True)
        self.assertEqual(restored.question_threads_for("epictetus"), before)
        self.assertEqual(restored.target_candidates_for("epicurus"), candidates)
        self.client.complete.assert_not_called()

    def test_private_choices_restore_from_the_committed_turn_without_reselecting(self):
        self.client.complete.side_effect = revisit_opening
        runtime = self.runtime(explicit=True)
        routes = dict(zip(DEFAULT_AGENTS, reversed(DEFAULT_AGENTS)))
        runtime.run_round("opening", recipients=routes)
        for _ in range(2):
            batch = runtime.run_round("response", recipients=routes, peer_understanding=True, dialogue_acts=True)
            self.assertTrue(batch.complete)
        self.client.complete.reset_mock()
        first, second, third = self.runtime(resume=True, explicit=True).restored
        self.assertFalse(first.target_selections)
        self.assertEqual(third.target_selections, batch.target_selections)
        reason = "Private reason to revisit the opening."
        for agent, peer in routes.items():
            self.assertEqual(second.target_selections[agent].reason, "Only eligible peer message.")
            self.assertEqual(third.target_selections[agent].target_message_id, "1-" + peer)
            self.assertEqual(third.target_selections[agent].reason, reason)
        self.assertNotIn(reason, repr(third))
        with closing(self.store._connect()) as db:
            for table in ("debate_messages", "debate_memories"):
                self.assertFalse(db.execute(f"SELECT 1 FROM {table} WHERE instr(payload, ?)", (reason,)).fetchone())
        self.client.complete.assert_not_called()

    def test_invalid_private_choice_cannot_redirect_a_saved_response(self):
        self.client.complete.side_effect = revisit_opening
        self.debate()
        self.client.complete.reset_mock()
        with closing(self.store._connect()) as db:
            clause = " WHERE round_id=3 AND agent_id='epicurus'"
            saved = json.loads(db.execute("SELECT payload FROM debate_turns" + clause).fetchone()[0])
            self.assertEqual(saved["version"], 2)
            for change in (None, {"target_message_id": "2-epictetus"}, {"reason": "  "}, {"extra": "invalid"}):
                with self.subTest(change=change):
                    payload = saved["payload"].copy()
                    if change is None:
                        del payload["target_selection"]
                    else:
                        payload["target_selection"] = dict(payload["target_selection"], **change)
                    with db:
                        db.execute("UPDATE debate_turns SET payload=?" + clause,
                                   (json.dumps(dict(saved, payload=payload)),))
                    with self.assertRaises(ValueError):
                        self.debate(resume=True)
        self.client.complete.assert_not_called()

    def test_legacy_explicit_response_replays_the_public_link_without_inventing_a_reason(self):
        self.client.complete.side_effect = revisit_opening
        events = self.debate()
        self.client.complete.reset_mock()
        with closing(self.store._connect()) as db:
            with db:
                db.execute("""UPDATE debate_turns SET payload=json_set(
                              json_remove(payload, '$.payload.target_selection'), '$.version', 1)""")
            history = private_history(db, self.store.load("pain"), "epicurus", 3)
            self.assertIsNone(history.target_selection)
        self.assertEqual(self.debate(resume=True), events)
        self.client.complete.assert_not_called()

    def test_rollback_and_retry_rebuild_exactly_one_link_per_committed_response(self):
        runtime = self.runtime()
        routes = dict(zip(DEFAULT_AGENTS, reversed(DEFAULT_AGENTS)))
        runtime.run_round("opening", recipients=routes)
        before = runtime.question_threads_for("epicurus")
        with closing(self.store._connect()) as db, db:
            db.execute("""CREATE TRIGGER reject_reply BEFORE INSERT ON debate_messages
                          WHEN NEW.message_id = '2-epicurus'
                          BEGIN SELECT RAISE(ABORT, 'write failed'); END""")
        with self.assertRaisesRegex(sqlite3.IntegrityError, "write failed"):
            runtime.run_round("response", recipients=routes, peer_understanding=True, dialogue_acts=True)
        self.assertEqual(runtime.question_threads_for("epicurus"), before)
        debate = self.store.load("pain")
        with closing(self.store._connect()) as db, db:
            with self.assertRaises(LookupError):
                question_snapshot(db, debate, "epicurus", 2)
            db.execute("DROP TRIGGER reject_reply")

        resumed = self.runtime(resume=True)
        self.assertEqual(resumed.question_threads_for("epicurus"), before)
        resumed.run_round("response", recipients=routes, peer_understanding=True, dialogue_acts=True)
        self.client.complete.reset_mock()
        after = resumed.question_threads_for("epicurus")
        self.assertEqual({t.status for t in before}, {"unanswered"})
        self.assertEqual([t.ref for t in after if t.status == "answered"],
                         [ArgumentRef("1-epictetus", "q1"), ArgumentRef("1-epicurus", "q1")])
        self.assertEqual([r.message_id for t in after for r in t.responses], ["2-epicurus", "2-epictetus"])
        with closing(self.store._connect()) as db:
            self.assertEqual(question_snapshot(db, debate, "epicurus", 1), before)
            self.assertEqual(question_snapshot(db, debate, "epicurus", 2), after)
        self.assertEqual(self.runtime(resume=True).question_threads_for("epicurus"), after)
        self.client.complete.assert_not_called()

    def test_committed_cross_round_reply_rebuilds_the_same_memory_and_question_links(self):
        from symposion.web.sessions import inspect_retrieval

        self.client.complete.side_effect = revisit_opening
        events = self.debate()
        self.assertEqual(len(events), 6)
        self.assertEqual(events[-1].message.target_message_id, "1-epictetus")
        self.client.complete.reset_mock()
        self.assertEqual(self.debate(resume=True), events)
        self.client.complete.assert_not_called()
        debate = self.store.load("pain")
        with closing(self.store._connect()) as db:
            private = private_snapshot(db, debate, "epicurus", 3)
            questions = question_snapshot(db, debate, "epicurus", 3)
        ref = ArgumentRef("1-epictetus", "q1")
        readings = [record for record, reading in private if reading]
        self.assertEqual([(r.ownership.round_id, r.refs) for r in readings], [(2, (ref,)), (3, (ref,))])
        threads = {q.ref: q for q in questions}
        self.assertEqual([r.message_id for r in threads[ref].responses], ["2-epicurus", "3-epicurus"])
        self.assertEqual(threads[ArgumentRef("2-epictetus", "q1")].status, "unanswered")
        trace = inspect_retrieval(self.store, debate.debate_id, 3, "epicurus")
        issue, = (c for c in trace["candidates"] if c["kind"] == "issue" and c["sources"] == [dict(
            message_id=ref.message_id, ref_id=ref.ref_id)])
        self.assertEqual((issue["match"], issue["outcome"], issue["chars"]), ("focus", "duplicate", 0))

    def test_resume_and_replay_resolve_question_ids_within_their_source_messages(self):
        def interrupt(event):
            if event.event == "round.started" and event.round_id == 3:
                raise KeyboardInterrupt

        with self.assertRaises(KeyboardInterrupt):
            self.debate(on_event=interrupt)

        events = self.debate(resume=True)
        self.assertEqual(len(events), 6)
        self.assertEqual([e.message.target_refs for e in events[2:]], [("q1",)] * 4)
        self.client.complete.reset_mock()
        self.assertEqual(self.debate(resume=True), events)
        self.client.complete.assert_not_called()

        debate = self.store.load("pain")
        reader, peer = DEFAULT_AGENTS
        self.assertEqual(events[1].message.argument.questions[0].addressed_to, reader)
        self.assertEqual(events[3].message.argument.questions[0].addressed_to, "all")
        with closing(self.store._connect()) as db:
            snapshot = private_snapshot(db, debate, reader, 2)
        record, = (r for r, reading in snapshot if reading is not None)
        self.assertEqual(record.refs, (ArgumentRef("1-epicurus", "q1"),))
        self.assertIn("Question and relevance", record.text)
        access = MemoryAccess(debate.user_id, debate.debate_id, self.config.agents, self.config.topology, 3,
                              tuple(e.message for e in events[:4]))
        self.assertEqual(record.sources_for(access, reader), (events[1].message,))
        with self.assertRaises(PermissionError):
            record.sources_for(access, peer)
        forged = replace(record, refs=(ArgumentRef("1-epicurus", "q2"),))
        with self.assertRaises(ValueError):
            forged.sources_for(access, reader)

        context = AgentContext(QUESTION, reader, 3, "response", access.inbox(reader), question_peer_id=peer)
        scope = build_scope(access, context, (record,), (), reading=events[4].result.reading)
        self.assertEqual(scope.query.focus, ArgumentRef("2-epicurus", "q1"))
        self.assertEqual(scope.query.focus_text, events[3].message.argument.questions[0].text)

    def test_answer_and_deferral_without_follow_ups_resume_with_a_premise_focus(self):
        self.client.complete.side_effect = lambda request: focus_question(request, follow_up=False)
        events = self.debate()
        self.assertEqual(len(events), 6)
        self.assertEqual([e.message.act.value for e in events[2:4]], ["answer_question", "defer"])
        for event in events[2:4]:
            self.assertEqual(event.message.target_refs, ("q1",))
            self.assertFalse(event.message.argument.questions)
            self.assertEqual(event.result.metrics["correction_count"], 0)
        self.assertEqual([e.message.target_refs for e in events[4:]], [("p1",), ("p1",)])
        debate = self.store.load("pain")
        with closing(self.store._connect()) as db:
            self.assertEqual(db.execute(
                "SELECT COUNT(*) FROM debate_memories WHERE kind='issue' AND round_id=2").fetchone()[0], 0)
            for through in (2, 3):
                threads = question_snapshot(db, debate, "epicurus", through)
                states = {t.ref: t.status for t in threads}
                self.assertEqual(states[ArgumentRef("1-epictetus", "q1")], "responded")
                self.assertEqual(states[ArgumentRef("1-epicurus", "q1")], "answered")
        self.client.complete.reset_mock()
        self.assertEqual(self.debate(resume=True), events)
        self.client.complete.assert_not_called()

    def test_replay_checks_act_and_clarification_recipient_even_when_both_copies_match(self):
        events = self.debate()
        self.assertEqual(len(events), 6)
        self.assertEqual(events[2].message.target_refs, ("q1",))
        self.assertEqual(events[2].message.argument.questions[0].addressed_to, "all")
        self.client.complete.reset_mock()
        for act, reason in (("agree", "selected peer focus"), ("clarify", "original questioner")):
            with self.subTest(act=act):
                with closing(self.store._connect()) as db, db:
                    db.execute("""UPDATE debate_messages SET payload=json_set(payload, '$.payload.act', ?)
                                  WHERE message_id='2-epictetus'""", (act,))
                    db.execute("""UPDATE debate_turns SET payload=json_set(payload, '$.payload.result.decision.act', ?)
                                  WHERE agent_id='epictetus' AND round_id=2""", (act,))
                with self.assertRaisesRegex(ValueError, reason):
                    self.debate(resume=True)
                self.client.complete.assert_not_called()
