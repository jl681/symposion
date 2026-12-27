import json
from contextlib import redirect_stderr
from io import StringIO
from dataclasses import FrozenInstanceError
from unittest.mock import Mock

from symposion.mas.centralized import run_centralized
from symposion.mas.debate import demo, structured_exchange_demo
from symposion.mas.decentralized import run_decentralized
from symposion.mas.hybrid import run_hybrid
from symposion.mas.independent import run_independent
from symposion.mas.messages import MessageKind
from symposion.mas.termination import TerminationPolicy
from tests.fixtures.debates import opening, structured_turn
from tests.fixtures.structured_exchange import StructuredExchangeTestCase


class RuntimeEventTests(StructuredExchangeTestCase):
    def setUp(self):
        super().setUp()
        self.events = []
        self.args = ("Private question", self.roster, self.client)

    def names(self):
        return [e.event for e in self.events]

    def test_tool_progress_arrives_before_the_next_request(self):
        calls = iter(opening(self.keys[0], 3) + opening(self.keys[1], 1))
        snapshots = []

        def complete(request):
            snapshots.append(self.names()[-1])
            return next(calls)

        self.client.complete.side_effect = complete
        results = run_independent(*self.args, on_event=self.events.append)
        self.assertTrue(all(r.answer for r in results))
        self.assertEqual(snapshots, ["agent.started", "tool.completed", "tool.completed"] * 2)
        self.assertEqual(self.names()[:2], ["debate.started", "round.started"])
        self.assertEqual(self.names()[-2:], ["round.committed", "debate.completed"])
        self.assertNotIn("message.published", self.names())
        self.assertEqual([(e.tool, e.step) for e in self.events if e.event == "tool.started"],
                         [("search", 1), ("read", 2), ("answer", 3)] * 2)
        self.assertEqual([e.input_tokens for e in self.events if e.event == "agent.completed"], [9, 3])
        self.assertEqual([e.sequence for e in self.events], list(range(1, len(self.events) + 1)))
        self.assertEqual(len({e.run_id for e in self.events}), 1)
        self.assertEqual(len({e.debate_id for e in self.events}), 1)
        self.assertTrue(all(e.schema_version == 1 for e in self.events))
        with self.assertRaises(FrozenInstanceError):
            self.events[0].sequence = 99
        wire = json.dumps([e.to_dict() for e in self.events])
        for secret in ("Private", "pain", self.keys[0], "interpretation"):
            self.assertNotIn(secret, wire)

    def test_chair_and_assignments_follow_commit_boundaries(self):
        for run in (run_centralized, run_hybrid):
            with self.subTest(run=run.__name__):
                self.events.clear()

                def preview(task):
                    kind = MessageKind.RESPONSE if task else MessageKind.OPENING
                    focus = task.source_node if task and run is run_hybrid else None
                    return structured_exchange_demo(kind, (), focus=focus)

                _, plan, responses = run(*self.args, script_factory=preview, on_event=self.events.append)
                self.assertTrue(all(r.answer for r in responses))
                messages = [e for e in self.events if e.event == "message.published"]
                self.assertEqual([e.round_id for e in messages], [1, 1, 2, 2])
                self.assertEqual([e.message_id for e in messages[2:]], [m.id for m in plan.messages])
                self.assertEqual(len(messages[0].recipient_ids), 2 if run is run_hybrid else 1)
                self.assertLess(self.names().index("chair.completed"), self.names().index("round.started", 2))
                for event in messages:
                    self.assertTrue(any(e.round_id == event.round_id and e.event == "round.committed"
                                        and e.sequence < event.sequence for e in self.events))
                self.assertEqual(self.names()[-1], "debate.completed")

    def test_private_progress_does_not_expose_peer_reading_or_revision(self):
        transcript = run_decentralized(
            *self.args, structured=True, peer_understanding=True, dialogue_acts=True,
            belief_revision=True, termination=TerminationPolicy(),
            script_factory=structured_exchange_demo, on_event=self.events.append)
        self.assertEqual(self.events[-1].code, transcript[-1].termination.stop_reason)
        self.assertEqual(self.names().count("message.published"), len(transcript))
        self.assertIn("assessment.completed", self.names())
        self.assertIn("peer_reading.completed", self.names())
        self.assertIn("dialogue_act.selected", self.names())
        self.assertNotIn("belief.revised", self.names())  # Scripted retention
        wire = json.dumps([e.to_dict() for e in self.events])
        for secret in (transcript[-1].result.reading.reason, transcript[-1].result.revision.reason,
                       transcript[0].message.body):
            self.assertNotIn(secret, wire)

    def test_chair_failure_terminates_after_committed_openings(self):
        self.client.complete.side_effect = (structured_turn(self.keys[0], "A")
                                            + structured_turn(self.keys[1], "B")
                                            + [OSError("private details")])
        run_hybrid(*self.args, on_event=self.events.append)
        self.assertEqual(self.names()[-2:], ["chair.failed", "debate.failed"])
        self.assertEqual(self.names().count("round.committed"), 1)
        self.assertNotIn("private details", str(self.events))

    def test_final_failure_reports_the_corrected_answers_error(self):
        from tests.fixtures.responses import response

        calls = opening(self.keys[0], 1)[:2]
        calls += [response("answer", interpretation="", citations=[self.keys[0]],
                           clarification="", application=""),
                  response("answer", interpretation="Second attempt", citations=["private-passage"],
                           clarification="What follows?", application="")]
        self.client.complete.side_effect = calls + opening(self.keys[1], 1)
        log = StringIO()
        with redirect_stderr(log):
            run_independent(*self.args, on_event=self.events.append)
        failed, = [event for event in self.events if event.event == "agent.failed"]
        self.assertEqual(failed.to_dict()["reason"],
                         "After answer retry: The answer cited a passage the agent had not read")
        self.assertIn(failed.reason, log.getvalue())
        self.assertNotIn("private-passage", log.getvalue())
        self.assertNotIn("private-passage", str(self.events))

    def test_observer_failure_does_not_interrupt_execution(self):
        sink = Mock(side_effect=RuntimeError("disconnected"))
        with self.assertLogs("symposion.mas.events", level="WARNING"):
            results = run_independent(*self.args, script=demo, on_event=sink)
        sink.assert_called_once()
        self.assertEqual([r.answer for r in results],
                         [r.answer for r in run_independent(*self.args, script=demo)])
