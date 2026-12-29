import sqlite3
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from symposion.domain.profile import EPICTETUS_PROFILE, EPICURUS_PROFILE
from symposion.mas.persistence.storage import DebateStore, StoredParticipant


class DebateStoreTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "sessions" / "debates.sqlite3"
        self.store = DebateStore(self.path, "alice")
        self.roster = tuple(StoredParticipant(p, "classics/" + p.agent_id)
                            for p in (EPICTETUS_PROFILE, EPICURUS_PROFILE))

    def create(self, store, name="pain"):
        return store.create(name, "幸福？", "hybrid", self.roster, config={"structured": True})

    def test_reopen_isolated_named_debates(self):
        original = self.create(self.store)
        other = DebateStore(self.path, "bob")
        self.assertEqual(other.list_debates(), ())
        with self.assertRaises(LookupError):
            other.load("pain")
        self.assertNotEqual(original.debate_id, self.create(other).debate_id)
        self.create(other, "other")
        reopened = DebateStore(self.path, "alice")
        with self.assertRaisesRegex(ValueError, "already exists"):
            self.create(reopened)
        self.assertEqual(reopened.list_debates(), ("pain",))
        self.assertEqual(reopened.load("pain"), original)
        self.assertEqual(original.participants, self.roster)
        self.assertEqual(original.config, {"structured": True})
        self.assertEqual(original.question, "幸福？")

    def test_participant_failure_rolls_back_debate(self):
        with closing(self.store._connect()) as db:
            db.execute("""CREATE TRIGGER fail_second BEFORE INSERT ON debate_participants
                          WHEN NEW.position = 1 BEGIN SELECT RAISE(ABORT, 'interrupted'); END""")
        with self.assertRaisesRegex(sqlite3.IntegrityError, "interrupted"):
            self.create(self.store)
        self.assertEqual(self.store.list_debates(), ())
        with closing(self.store._connect()) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM debate_participants").fetchone()[0], 0)

    def test_invalid_metadata(self):
        for topology, roster in (("unknown", self.roster), ("hybrid", self.roster[:1] * 2)):
            with self.assertRaises(ValueError):
                self.store.create("pain", "Q", topology, roster, config={})
        self.assertEqual(self.store.list_debates(), ())

    def test_private_memory_and_vector_foreign_keys(self):
        first = self.create(self.store).debate_id
        second = self.create(self.store, "another").debate_id
        with closing(self.store._connect()) as db, db:
            db.execute("""INSERT INTO debate_rounds (debate_id, round_id, stage, orchestration_state)
                          VALUES (?, 1, 'opening', '{}')""", (first,))
            message = """INSERT INTO debate_messages
                         (debate_id, committed_round, message_id, sender_id, payload)
                         VALUES (?, 1, 'msg', ?, '{}')"""
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute(message, (first, "outsider"))
            db.execute(message, (first, "chair"))
            turn = "INSERT INTO debate_turns VALUES (?, 1, 'epictetus', '{}')"
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute(turn, (second,))
            db.execute(turn, (first,))
            memory = """INSERT INTO debate_memories VALUES
                        (?, 'm', 1, ?, 'belief', ?, 'epictetus', '[]', '[]', '{}')"""
            for owner, author in (("epictetus", "epicurus"), ("epicurus", "epicurus")):
                with self.assertRaises(sqlite3.IntegrityError):
                    db.execute(memory, (first, owner, author))
            db.execute(memory, (first, "epictetus", "epictetus"))
            vector = "INSERT INTO debate_embeddings VALUES (?, 'm', 'e5', ?, 1, ?)"
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute(vector, (second, b"hash", bytes(4)))
            db.execute(vector, (first, b"hash", bytes(4)))
            self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_debate_does_not_modify_legacy_chat_rows_with_the_same_name(self):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("CREATE TABLE turns (session TEXT, question TEXT)")
            db.execute("INSERT INTO turns VALUES ('pain', 'Older question')")
        store = DebateStore(self.path, "alice")
        self.create(store)
        self.assertEqual(store.list_debates(), ("pain",))
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute("SELECT * FROM turns").fetchall(), [("pain", "Older question")])
