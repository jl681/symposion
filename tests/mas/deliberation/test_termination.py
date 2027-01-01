import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock

from symposion.domain.argument import Argument
from symposion.domain.profile import EPICTETUS_PROFILE, EPICURUS_PROFILE
from tests.fixtures.model import debate as run_debate_cli
from symposion.evaluation.termination import load_rounds, replay
from symposion.knowledge.corpus import Corpus
from symposion.mas.communication.messages import DebateMessage
from symposion.mas.deliberation.termination import TerminationPolicy
from symposion.mas.runtime import Participant
from symposion.mas.topology.decentralized import run_decentralized
from symposion.paths import PACKAGE
from tests.fixtures.arguments import graph
from tests.fixtures.debates import choose, structured_turn, summary
from tests.fixtures.responses import response


def assessment(n, status, new=(), extra=()):
    relation = {"continue": "open", "consensus": "agreement", "no_progress": "stalled",
                "needs_user_input": "shared_ambiguity"}.get(status, status)
    changes = [dict(kind="clarification", ref=f"{n}-{author}/t1", summary="Same condition")
               for author in ("epictetus", "epicurus")]
    changes.extend(dict(kind="counterexample", ref=f"{n}-epictetus/q1", summary=text) for text in new)
    questions = [f"{n}-epictetus/q1", f"{n}-epicurus/q1"] if relation == "shared_ambiguity" else []
    return response("assess_progress", relation=relation, reason="Public comparison",
                    question_refs=[*questions, *extra], changes=changes,
                    unresolved_issues=[], question_for_user="" if relation in ("open", "agreement") else "What pain?")


def publication(n, author, peer, *, act=None, user_question=False):
    data = graph(question=n == 1)
    if n == 1:
        data["nodes"][-1]["addressed_to"] = peer
    if user_question:
        data["nodes"] += (dict(id="q2", role="question", basis="application",
                               text="What pain?", citations=[], addressed_to="user"),)
    argument = Argument.from_dict(data)
    return DebateMessage(f"{n}-{author}", n, author, (peer,), "response" if act else "opening",
                         argument.render(), argument=argument, passage_ids=argument.passage_ids,
                         target_message_id=f"{n-1}-{peer}" if act else None,
                         target_refs=("q1",) if act else (), act=act)


class TerminationTests(unittest.TestCase):
    def setUp(self):
        self.client = Mock(model="fixture")
        self.roster = [Participant(p, Corpus(PACKAGE / "data" / p.agent_id))
                       for p in (EPICTETUS_PROFILE, EPICURUS_PROFILE)]
        for stream in (redirect_stdout(StringIO()), redirect_stderr(StringIO())):
            stream.__enter__()
            self.addCleanup(stream.__exit__, None, None, None)

    def debate(self, checks, limit=5):
        calls = []
        for n, check in enumerate([None, *checks], 1):
            for p in self.roster:
                if n > 1:
                    calls.extend([summary(), choose("clarify")])
                calls.extend(structured_turn(p.corpus.search("pain")[0].id, "Thesis",
                                             ("p1",) if n > 1 else ()))
            if check is not None:
                calls.append(check)
        self.client.complete.side_effect = calls
        return run_decentralized("Pain?", self.roster, self.client, structured=True,
                                 peer_understanding=True, dialogue_acts=True,
                                 termination=TerminationPolicy(2, limit))

    def test_consensus_and_private_boundary(self):
        events = self.debate([assessment(2, "consensus")])
        self.assertEqual(len(events), 4)
        self.assertEqual(events[-1].termination.stop_reason, "consensus")
        self.assertEqual(events[-1].termination.metrics["llm_calls"], 1)
        request = self.client.complete.call_args.args[0]
        fields = request["tools"][0]["function"]["parameters"]["properties"]
        refs = fields["changes"]["items"]["properties"]["ref"]["enum"]
        self.assertIn("2-epicurus/t1", refs)
        self.assertNotIn("1-epicurus/t1", refs)
        self.assertNotIn("2-epicturus/t1", refs)
        self.assertEqual(set(fields["question_refs"]["items"]["enum"]),
                         {f"{n}-{a}/q1" for n in (1, 2) for a in ("epictetus", "epicurus")})
        self.assertNotIn("private-clarify", str(request))
        self.assertNotIn("Private assessment", str(request))

    def test_no_follow_up_does_not_end_a_debate_or_revive_an_earlier_user_question(self):
        a, b = "epictetus", "epicurus"
        for prior, current in ((False, False), (True, False), (True, True)):
            with self.subTest(prior=prior, current=current):
                messages = [publication(1, a, b, user_question=prior), publication(1, b, a),
                            publication(2, a, b, act="answer_question"),
                            publication(2, b, a, act="defer", user_question=current)]
                self.client.complete.return_value = assessment(2, "continue")
                decision = TerminationPolicy().check(self.client, "Pain?", messages, None)
                self.assertIsNone(decision.error)
                self.assertIsNone(decision.stop_reason)
                self.assertIsNone(decision.question_for_user)
                self.assertEqual(decision.assessment.question_for_user, "")
                request = self.client.complete.call_args.args[0]
                fields = request["tools"][0]["function"]["parameters"]["properties"]
                self.assertNotIn("shared_ambiguity", fields["relation"]["enum"])
                self.assertEqual(fields["question_refs"]["maxItems"], 0)
                self.assertNotIn("enum", fields["question_refs"]["items"])
                self.assertEqual(json.loads(request["messages"][-1]["content"])["question_refs"], [])
                limit = TerminationPolicy(max_rounds=2).check(self.client, "Pain?", messages, None)
                self.assertEqual(limit.question_for_user, "What pain?" if current else None)

    def test_two_current_user_questions_still_require_an_earlier_user_question(self):
        a, b = "epictetus", "epicurus"
        messages = [publication(1, a, b), publication(1, b, a),
                    publication(2, a, b, act="answer_question", user_question=True),
                    publication(2, b, a, act="defer", user_question=True)]
        self.client.complete.return_value = assessment(2, "continue")
        TerminationPolicy().check(self.client, "Pain?", messages, None)
        fields = self.client.complete.call_args.args[0]["tools"][0]["function"]["parameters"]["properties"]
        self.assertNotIn("shared_ambiguity", fields["relation"]["enum"])
        messages[0] = publication(1, a, b, user_question=True)
        TerminationPolicy().check(self.client, "Pain?", messages, None)
        fields = self.client.complete.call_args.args[0]["tools"][0]["function"]["parameters"]["properties"]
        self.assertIn("shared_ambiguity", fields["relation"]["enum"])
        self.assertEqual(fields["question_refs"]["items"]["enum"],
                         ["1-epictetus/q2", "2-epictetus/q2", "2-epicurus/q2"])

    def test_repeated_question_with_new_argument_continues(self):
        events = self.debate([assessment(2, "continue"),
                              assessment(3, "needs_user_input", ["Counterexample"], ["2-epicurus/q1"]),
                              assessment(4, "needs_user_input", extra=["3-epicurus/q1"]),
                              assessment(5, "needs_user_input", extra=["4-epicurus/q1"])], limit=6)
        self.assertEqual(len(events), 10)
        self.assertEqual(events[7].termination.policy_reason, "await_confirmation")
        self.assertIsNone(events[5].termination.stop_reason)
        self.assertEqual(events[-1].termination.stop_reason, "needs_user_input")
        self.assertEqual(events[-1].message.target_message_id, "4-epictetus")

    def test_invalid_reference_and_network_error_reset_streak(self):
        events = self.debate([assessment(2, "no_progress"),
                              assessment(3, "no_progress", extra=["1-epicurus/x9"]),
                              assessment(4, "no_progress"), OSError("offline"), None], limit=6)
        self.assertIn("references", events[5].termination.error)
        self.assertIn("offline", events[9].termination.error)
        self.assertEqual(events[-1].termination.stop_reason, "max_rounds")
        self.assertIsNone(events[-1].termination.metrics)

        self.assertTrue(events[-1].termination.question_for_user)

    def test_failed_opening_skips_assessment_and_commit(self):
        self.client.complete.side_effect = OSError("offline")
        events = run_decentralized("Pain?", self.roster, self.client, structured=True,
                                   peer_understanding=True, dialogue_acts=True, belief_revision=True,
                                   termination=TerminationPolicy())
        self.assertEqual(events[-1].termination.stop_reason, "agent_failure")
        self.assertTrue(all(event.beliefs_after is None for event in events))
        self.assertEqual(self.client.complete.call_count, 2)

    def test_two_consecutive_assessments(self):
        for status in ("no_progress", "stable_disagreement"):
            events = self.debate([assessment(2, status), assessment(3, status)])
            self.assertIsNone(events[3].termination.stop_reason)
            self.assertEqual(events[5].termination.stop_reason, status)

    def test_cli_limits_and_transcript(self):
        args = ["debate"]
        for flags in (["--min-rounds", "2"], ["--dynamic-termination", "--max-rounds", "1"]):
            with self.assertRaises(SystemExit):
                run_debate_cli(args + flags)
        with TemporaryDirectory() as folder:
            path = Path(folder) / "log.jsonl"
            run_debate_cli(args + ["--dynamic-termination", "--transcript", str(path)])
            rows = list(map(json.loads, path.read_text().splitlines()))
        self.assertEqual(len(rows), 8)
        self.assertEqual(sum("termination" in row for row in rows), 4)
        self.assertEqual(rows[-1]["termination"]["stop_reason"], "needs_user_input")
        self.assertIsNotNone(rows[-1]["beliefs_after"])

    def test_duplicate_status_requires_link_to_prior_question(self):
        events = self.debate([assessment(2, "needs_user_input", extra=["1-epicurus/q1"]),
                              assessment(3, "needs_user_input", extra=["1-epicurus/q1"]),
                              assessment(4, "needs_user_input", extra=["3-epicurus/q1"])])
        self.assertEqual(events[3].termination.policy_reason, "await_confirmation")
        self.assertEqual(events[5].termination.policy_reason, "unconfirmed_question")
        self.assertEqual(events[7].termination.stop_reason, "needs_user_input")

    def test_replay_ignores_failed_round_and_records_invalid_calls(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "debate.jsonl"
            run_debate_cli(["debate", "--no-belief-revision", "--dynamic-termination",
                            "--transcript", str(path)])
            rows = list(map(json.loads, path.read_text().splitlines()))
            rows[5]["message"] = None
            rows[5]["result"]["error"] = "failed"
            path.write_text("".join(json.dumps(r) + "\n" for r in rows[:6]))
            self.client.complete.return_value = assessment(2, "needs_user_input")
            results = list(replay(*load_rounds(path), client=self.client))
            self.assertEqual(len(results), 2)
            self.assertEqual(self.client.complete.call_count, 1)
            self.assertNotIn("3-epictetus", str(self.client.complete.call_args))
            check = results[-1]["termination"]
            self.assertIn("earlier question", check["error"])
            args = check["rejected_calls"][0]["arguments"]
            self.assertEqual(args["relation"], "shared_ambiguity")
            self.assertEqual(len(args["question_refs"]), 2)
            rows[3]["termination"] = check
            path.write_text("".join(json.dumps(r) + "\n" for r in rows[:4]))
            offline = list(replay(*load_rounds(path)))
            self.assertEqual(offline[-1]["termination"]["error"], check["error"])

    def test_classification_and_legacy_replay(self):
        from symposion.mas.deliberation.termination import _parse
        from dataclasses import asdict

        events = self.debate([assessment(2, "consensus")])
        messages = [event.message for event in events]
        result = events[-1].termination.assessment
        policy = TerminationPolicy()
        data = json.loads(json.dumps(asdict(result)))
        self.assertEqual(_parse(data, messages, recorded=True), result)
        for kind in ("restatement", "clarification", "new_evidence", "counterexample",
                     "new_premise", "scope_change", "belief_revision", "uncertain"):
            data["changes"][0]["kind"] = kind
            parsed = _parse(data, messages, recorded=True)
            if parsed.has_progress:
                self.assertEqual(parsed.status, "continue")
            decision = policy.decide(messages, None, parsed)
            if kind == "uncertain":
                self.assertFalse(parsed.has_progress)
                self.assertEqual(decision.policy_reason, "uncertain")
            self.assertEqual(decision.stop_reason == "consensus", kind in ("restatement", "clarification"))
        data["changes"][1]["kind"] = "new_evidence"
        mixed = _parse(data, messages, recorded=True)
        self.assertEqual(policy.decide(messages, None, mixed).policy_reason, "new_arguments")
        data["changes"][0]["ref"] = "1-epictetus/t1"
        with self.assertRaises(ValueError):
            _parse(data, messages, recorded=True)
        legacy = dict(status="consensus", reason="Old", new_arguments=["Unknown change"],
                      supporting_refs=["2-epictetus/t1", "2-epicurus/t1"],
                      unresolved_issues=[], question_for_user="")
        self.assertTrue(_parse(legacy, messages, recorded=True).has_progress)
        with self.assertRaises(ValueError):
            _parse(legacy, messages)
