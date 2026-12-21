import unittest
from dataclasses import replace

from symposion.agent.actions import Answer
from symposion.agent.dialogue import Turn
from symposion.agent.structured_memory import (
    Commitment, MemoryCandidate, MemoryKind, validate_memory,
)


class StructuredMemoryTests(unittest.TestCase):
    def setUp(self):
        self.turn = Turn(
            "I define freedom as non-interference. What if Mill disagrees?",
            Answer("Who may interfere?", "Mill distinguishes harm from offense.",
                   "Consider a noisy neighbor.", ("p1",)),
        )
        self.candidate = MemoryCandidate(
            kind="definition", quote="I define freedom as non-interference.",
            subject="user", commitment="endorsed", source_field="question",
        )

    def validate(self, **changes):
        return validate_memory(replace(self.candidate, **changes), self.turn, turn_id=17)

    def test_definition_uses_caller_id_and_typed_labels(self):
        memory = self.validate()
        self.assertEqual(memory.turn_id, 17)
        self.assertIs(memory.kind, MemoryKind.DEFINITION)
        self.assertIs(memory.commitment, Commitment.ENDORSED)
        self.assertEqual(memory.speaker, "user")

    def test_speaker_is_distinct_from_attributed_subject(self):
        memory = self.validate(kind="claim", source_field="interpretation",
                               quote=self.turn.answer.interpretation,
                               subject="mill", commitment="reported")
        self.assertEqual((memory.speaker, memory.subject), ("mill_agent", "mill"))

    def test_multiple_sources_in_one_turn(self):
        for field, kind in [("clarification", "open_question"), ("application", "claim")]:
            memory = self.validate(kind=kind, source_field=field, subject="mill_agent",
                                   quote=getattr(self.turn.answer, field), commitment="unknown")
            self.assertEqual(memory.source_field, field)
            self.assertEqual(memory.turn_id, 17)

    def test_invalid_labels_fields_and_quotes(self):
        for changes in [
            dict(kind="belief"), dict(subject=""), dict(commitment="certain"),
            dict(source_field="citations"), dict(source_field=[]),
            dict(quote=" "), dict(quote=None), dict(quote="Invented."),
            dict(quote=self.turn.answer.application),
            dict(kind="open_question", quote="What if Mill disagrees?"),
        ]:
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.validate(**changes)

    def test_assistant_cannot_supply_user_position(self):
        with self.assertRaisesRegex(ValueError, "User positions"):
            self.validate(source_field="application", quote=self.turn.answer.application)

    def test_turn_id_must_be_a_positive_integer(self):
        for key in (0, -1, True, 1.5, "1"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                validate_memory(self.candidate, self.turn, turn_id=key)

    def test_hypothesis_preserves_original_wording(self):
        turn = replace(self.turn, question="假如自由意味着不受干涉，会怎样？")
        candidate = replace(self.candidate, quote=turn.question, commitment="hypothetical")
        memory = validate_memory(candidate, turn, turn_id=1)
        self.assertIs(memory.commitment, Commitment.HYPOTHETICAL)
        self.assertEqual(memory.quote, turn.question)
