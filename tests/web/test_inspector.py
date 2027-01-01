import json
import sqlite3
from contextlib import closing
from unittest.mock import patch

from tests.fixtures.live_api import LiveAPITestCase
from tests.fixtures.questions import revisit_opening


class InspectorTests(LiveAPITestCase):
    def test_topology_routes_use_commit_round_and_preserve_recipients(self):
        for topology, counts in {
            "independent": [(0, 0)],
            "decentralized": [(2, 2), (2, 2), (2, 2)],
            "centralized": [(2, 2), (2, 2)],
            "hybrid": [(2, 4), (2, 2)],
        }.items():
            with self.subTest(topology=topology):
                key = self.resume_saved(topology)
                events = self.events(key)
                rounds = self.request(key)["rounds"]
                self.assertEqual(len(rounds), len(counts))
                for row, (messages, deliveries) in zip(rounds, counts):
                    routes = row["messages"]
                    self.assertEqual(len(routes), messages)
                    self.assertEqual(sum(len(m["recipient_ids"]) for m in routes), deliveries)
                    self.assertCountEqual(
                        [(m["id"], m["sender_id"], m["recipient_ids"]) for m in routes],
                        [(e["message_id"], e["agent_id"], e["recipient_ids"]) for e in events
                         if e["event"] == "message.published" and e["round_id"] == row["round_id"]])
                if topology in ("centralized", "hybrid"):
                    openings = {m["id"] for m in rounds[0]["messages"]}
                    for task in rounds[1]["messages"]:
                        self.assertEqual(task["sender_id"], "chair")
                        self.assertEqual(task["recipient_ids"], [task["payload"]["recipient"]])
                        self.assertIn(task["payload"]["source_message"], openings)
                        self.assertTrue(task["payload"]["excerpt"])

    def test_metrics_exclude_nested_usage_and_private_diagnostics(self):
        from symposion.web.sessions import public_metrics

        metrics = public_metrics("speaker", {
            "llm_calls": 5, "input_tokens": None, "output_tokens": 0,
            "peer_understanding": {"llm_calls": 2}, "correction_reasons": ["SECRET"],
            "turn_ms": 7.5, "cache_hits": True, "llm_ms": -1, "request_errors": "SECRET",
        })
        self.assertEqual(metrics["llm_calls"], 5)
        self.assertEqual(metrics["turn_ms"], 7.5)
        self.assertEqual(metrics["output_tokens"], 0)
        for key in ("input_tokens", "cache_hits", "llm_ms", "request_errors"):
            self.assertIsNone(metrics[key])
        self.assertNotIn("SECRET", str(metrics))
        self.assertNotIn("peer_understanding", metrics)

        for topology in ("hybrid", "decentralized"):
            key = (self.start(name=topology, dynamic_termination=True) if topology == "decentralized"
                   else self.resume_saved(topology))
            self.assertEqual(self.events(key)[-1]["event"], "debate.completed")
            rounds = self.request(key)["rounds"]
            for row in rounds:
                speakers = [m for m in row["metrics"] if m["actor"] in ("epictetus", "epicurus")]
                self.assertEqual(len(speakers), 2)
                for m in speakers:
                    self.assertGreater(m["llm_calls"], 0)
                    self.assertGreaterEqual(m["turn_ms"], 0)
                    self.assertEqual(m["correction_count"], 0)
                    self.assertEqual(m["rejection_count"], 0)
            extra = "chair" if topology == "hybrid" else "orchestrator"
            self.assertEqual([m["actor"] for m in rounds[1]["metrics"]].count(extra), 1)

    def test_inspector_scope_evidence_and_private_opt_in(self):
        key = self.start(name="inspect")
        self.assertEqual(self.events(key)[-1]["event"], "debate.completed")
        path = key + "/rounds/2/agents/epictetus"
        public = self.request(path)
        self.assertEqual(set(public), {"tools", "passages"})
        self.assertEqual(public, {"tools": ["answer"], "passages": []})
        opening = path.replace("/2/", "/1/")
        cited = self.request(opening)
        self.assertEqual(cited["tools"], ["search", "read", "answer"])
        answer = self.request(key)["rounds"][0]["answers"][0]
        self.assertEqual([p["id"] for p in cited["passages"]], answer["citations"])
        self.assertTrue(cited["passages"][0]["text"])
        with patch("symposion.web.sessions.Corpus.fingerprint", return_value="changed"):
            self.assertEqual(self.request(opening)["passages"], [])
        self.request(path.replace("epictetus", "mill"), status=404)
        self.request(path.replace("/2/", "/99/"), status=404)
        private = path + "/diagnostics"
        self.request(private, {"confirm": True}, status=403)
        enabled = self.serve("alice", allow_diagnostics=True)
        self.request(private, {"confirm": False}, port=enabled, status=403)
        self.request(private, {"confirm": 1}, port=enabled, status=422)
        data = self.request(private, {"confirm": True}, port=enabled)
        self.assertEqual(data.pop("target_selection"), {
            "target_message_id": "1-epicurus", "reason": "Only eligible peer message."})
        self.assertIn("thesis", data["reading"])
        self.assertIn("act", data["decision"])
        self.assertNotIn('"reason":', json.dumps(data))
        self.assertEqual(self.request(path, port=enabled), public)
        other = self.serve("bob", allow_diagnostics=True)
        self.request(path, port=other, status=404)
        self.request(private, {"confirm": True}, port=other, status=404)

    def test_only_verified_private_diagnostics_reveal_the_selected_message_reason(self):
        self.calls.side_effect = revisit_opening
        key = self.start(name="target")
        events = self.events(key)
        self.assertEqual(events[-1]["event"], "debate.completed")
        self.calls.reset_mock()
        self.port = self.serve("alice", allow_diagnostics=True)
        path = key + "/rounds/3/agents/epicurus"
        consent = {"confirm": True}
        reason = "Private reason to revisit the opening."
        replay = self.request(key)
        reply = next(m for m in replay["rounds"][2]["messages"] if m["sender_id"] == "epicurus")
        self.assertEqual((reply["target_message_id"], reply["target_refs"]), ("1-epictetus", ["q1"]))
        self.assertNotIn(reason, str((events, replay, self.request(path), self.request(path + "/questions"),
                                      self.request(path + "/shared-memory"), self.request(path + "/memory", consent),
                                      self.request(path + "/retrieval-trace", consent))))
        private = path + "/diagnostics"
        self.assertNotIn("target_selection", self.request(private.replace("/3/", "/1/"), consent))
        data = self.request(private, consent)
        self.assertEqual(data["target_selection"], {"target_message_id": "1-epictetus", "reason": reason})
        self.assertEqual((data["reading"]["message_id"], data["reading"]["focus_ref"]), ("1-epictetus", "q1"))
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("""UPDATE debate_turns SET payload=json_set(
                          payload, '$.payload.target_selection.target_message_id', '2-epictetus')
                          WHERE round_id=3 AND agent_id='epicurus'""")
        self.assertNotIn(reason.encode(), self.request(private, consent, status=409))
        self.assertEqual(self.request(key), replay)
        other = self.request(private.replace("epicurus", "epictetus"), consent)
        self.assertEqual(other["target_selection"]["target_message_id"], "1-epicurus")
        self.calls.assert_not_called()
