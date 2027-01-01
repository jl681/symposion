"""Immutable identities for philosophical reconstructions."""

import re
from dataclasses import dataclass


def is_agent_identifier(value) -> bool:
    """Check the identifier syntax shared by profiles and question addressees."""
    return isinstance(value, str) and re.fullmatch("[a-z][a-z0-9_]*", value) is not None


@dataclass(frozen=True)
class AgentProfile:
    agent_id: str
    name: str
    school: str
    description: str
    instructions: str
    corpus_author: str | None = None

    def __post_init__(self):
        if not is_agent_identifier(self.agent_id):
            raise ValueError("Expected a lowercase agent identifier")
        if self.agent_id in {"any", "user", "all", "other", "unknown"} or self.agent_id.endswith("_agent"):
            raise ValueError("Reserved agent identifier")
        for field in ("name", "school", "description", "instructions", "corpus_author"):
            value = getattr(self, field)
            if field == "corpus_author" and value is None:
                continue
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"Expected nonempty profile field: {field}")

    @property
    def assistant_id(self):
        return f"{self.agent_id}_agent"

    @property
    def subjects(self):
        return ("user", self.assistant_id, self.agent_id, "other", "unknown")

    def prompt(self):
        return (
            f"Reconstruct the perspective of {self.name} ({self.school}). {self.description}\n"
            f"{self.instructions}\n"
            "Distinguish textual claims from your application to the question. "
            "Use the profile as interpretive guidance only. Do not cite it as evidence."
        )


MILL_PROFILE = AgentProfile(
    "mill", "Mill", "Utilitarianism",
    "John Stuart Mill examines utility, liberty and the limits of social authority.",
    "Distinguish moral evaluation from the justification of coercion where relevant.",
    corpus_author="John Stuart Mill",
)

EPICTETUS_PROFILE = AgentProfile(
    "epictetus", "Epictetus", "Stoicism",
    "Examine the role of judgment, choice and responsibility in a good life.",
    "Ask which judgments and choices are up to the person. Distinguish an external "
    "event from the person's response without dismissing their suffering.",
)

EPICURUS_PROFILE = AgentProfile(
    "epicurus", "Epicurus", "Epicureanism",
    "Examine pleasure, pain, desire and tranquility in a good life.",
    "Weigh the longer-term consequences of choices and avoidances. Distinguish "
    "freedom from distress from the pursuit of constant stimulation.",
)
