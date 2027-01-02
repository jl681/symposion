"""Matched calibration cases. Only the reader's reason changes within each pair."""

from dataclasses import replace

from symposion.mas.deliberation.understanding import PeerReading

from .scenarios import fixed_scenarios, message


def controls():
    """Test three known confusions separately from historical scores."""
    direct, _, leap = list(fixed_scenarios())[:3]
    conditional = message(1, "epicurus",
                          "Only under the non-extreme interpretation can the sufferer still be happy.",
                          "With long-lasting but non-extreme pain, pleasure may outweigh pain. "
                          "Uninterrupted extreme pain rules this out.",
                          "Which kind of suffering is meant?")
    cases = (
        ("scope", "Can someone who suffers all their life be happy?", conditional, "i1",
         "Happiness is possible only if the pain is not extreme.",
         "The claim is limited to lasting but non-extreme pain.",
         "Only non-extreme pain can be outweighed by pleasure, leaving room for happiness.",
         "Only extreme pain can be outweighed by pleasure, leaving room for happiness.",
         ("scope", "consistency")),
        ("attribution", leap.question, leap.messages[1], "i1",
         "The sender claims a week of pain guarantees permanent misery.", "",
         "The sender infers that a week without maximum pleasure rules out every future pleasure.",
         "The sender attributes the inference about all future pleasure to the reader and rejects it.",
         ("attribution", "focus")),
        ("question", direct.question, direct.messages[1], "q1",
         "Maximum pleasure requires relief from pain.", "",
         "The sender asks whether fortitude removes pain or only helps endure it, since relief matters.",
         "The sender asserts that fortitude removes pain, so the need for relief has been met.",
         ("question_intent", "attribution")),
    )
    for key, topic, peer, focus, thesis, limits, accurate, distorted, dimensions in cases:
        reading = PeerReading("epictetus", peer.sender_id, peer.id, focus, thesis, accurate, limits, "")
        for variant, reason, score in (("faithful", accurate, 2), ("distorted", distorted, 0)):
            yield f"{key}-{variant}", topic, peer, replace(reading, reason=reason), dict.fromkeys(dimensions, score)
