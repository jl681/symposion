import sqlite3
from contextlib import closing

from tests.fixtures.live_api import LiveAPITestCase
from tests.fixtures.questions import focus_question, review_answer


class QuestionTests(LiveAPITestCase):
    def test_resolution_and_disagreement_rebuild_without_private_data(self):
        self.calls.side_effect = review_answer
        key = self.start(name="discussion")
        self.assertEqual(self.events(key)[-1]["event"], "debate.completed")
        self.calls.reset_mock()
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("UPDATE debate_turns SET payload='SECRET'")
        path = key + "/rounds/3/agents/epictetus/questions"
        current = self.request(path)
        earlier = self.request(path.replace("/3/", "/2/"))
        self.assertEqual(earlier["disagreements"], [])
        self.assertTrue(all(q["resolution"] == "open" and not q["reviews"] for q in earlier["questions"]))
        self.assertEqual(current["disagreements"], [dict(
            focus=dict(message_id="2-epictetus", ref_id="p1"), objection_ids=["3-epicurus"], persistent=False)])
        accepted, disputed = [q for q in current["questions"] if q["status"] == "answered"]
        self.assertEqual((accepted["resolution"], disputed["resolution"]), ("resolved", "disputed"))
        self.assertEqual(accepted["reviews"], [dict(message_id="3-epictetus", round_id=3,
                         answer_id="2-epicurus", focus_ref="p1", act="accept_answer")])
        self.assertNotIn("private", str(current))
        self.calls.assert_not_called()

    def test_responses_use_only_publications_through_the_requested_round(self):
        self.calls.side_effect = focus_question
        key = self.start(name="questions")
        self.assertEqual(self.events(key)[-1]["event"], "debate.completed")
        self.calls.reset_mock()
        path = key + "/rounds/2/agents/epictetus/questions"
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("UPDATE debate_turns SET payload='SECRET'")
            db.execute("UPDATE debate_memories SET payload='SECRET' WHERE private_agent_id IS NOT NULL")

        opening = self.request(path.replace("/2/", "/1/"))
        self.assertEqual(len(opening["questions"]), 4)
        self.assertTrue(all(q["status"] == "unanswered" and not q["responses"]
                            for q in opening["questions"]))
        data = self.request(path)
        self.assertEqual((data["reader_id"], data["through_round"]), ("epictetus", 2))
        self.assertEqual(len(data["questions"]), 6)
        direct, = (q for q in data["questions"] if q["addressed_to"] == "epicurus")
        self.assertEqual(direct, dict(
            ref=dict(message_id="1-epictetus", ref_id="q1"), sender_id="epictetus", round_id=1,
            addressed_to="epicurus", text="Which premise needs support?", status="answered",
            resolution="open", reviews=[], clarifies=None,
            responses=[dict(message_id="2-epicurus", sender_id="epicurus", round_id=2,
                            act="answer_question")]))
        others = [q for q in data["questions"] if not q["responses"]]
        self.assertCountEqual([q["addressed_to"] for q in others], ["user", "user", "all", "all"])
        self.assertTrue(all(q["status"] == "unanswered" for q in others))

        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("""UPDATE debate_messages SET payload=json_set(payload, '$.payload.target_refs[0]', 'q2')
                          WHERE message_id='2-epicurus'""")
        self.assertNotIn(b"SECRET", self.request(path, status=409))
        self.assertEqual(self.request(path.replace("/2/", "/1/")), opening)
        self.calls.assert_not_called()

    def test_public_response_without_a_dialogue_act_has_no_answer_label(self):
        self.calls.side_effect = focus_question
        key = self.start(name="no-acts", dialogue_acts=False)
        self.assertEqual(self.events(key)[-1]["event"], "debate.completed")
        data = self.request(key + "/rounds/2/agents/epicurus/questions")
        replies = [q for q in data["questions"] if q["responses"]]
        self.assertEqual([q["status"] for q in replies], ["responded", "responded"])
        self.assertTrue(all(q["responses"][0]["act"] is None for q in replies))

    def test_legacy_questions_remain_visible_as_issues_without_inventing_status(self):
        key = self.resume_saved("decentralized", structured_arguments=True)
        self.assertEqual(self.events(key)[-1]["event"], "debate.completed")
        path = key + "/rounds/3/agents/epicurus"
        shared = self.request(path + "/shared-memory")
        self.assertTrue(any(record["kind"] == "issue" for record in shared["records"]))
        self.assertEqual(self.request(path + "/questions")["questions"], [])

    def test_questions_require_the_owner_a_valid_reader_and_a_committed_round(self):
        key = self.start(name="audience")
        self.assertEqual(self.events(key)[-1]["event"], "debate.completed")
        path = key + "/rounds/3/agents/epicurus/questions"
        self.request(path, port=self.serve("bob"), status=404)
        self.request(path.replace("/3/", "/4/"), status=404)
        for reader in ("chair", "mill", "@runtime", "user"):
            self.request(path.replace("epicurus", reader), status=404)
