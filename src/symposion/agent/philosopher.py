"""Bind one philosopher's identity, evidence and conversation to the shared runtime."""

from dataclasses import InitVar, dataclass, field

from symposion.agent.session import Session
from symposion.domain.profile import AgentProfile
from symposion.agent.tool_registry import ToolRegistry
from symposion.knowledge.corpus import Corpus
from symposion.models.client import ModelClient


def validate_corpus(profile: AgentProfile, corpus: Corpus):
    author = profile.corpus_author or profile.name
    if corpus.authors != {author}:
        raise ValueError(f"Expected a corpus authored only by {author}")


@dataclass(frozen=True, eq=False)
class PhilosopherAgent:
    profile: AgentProfile
    corpus: Corpus
    model: ModelClient
    window_size: int | None = None
    structured_memory: bool = False
    recall: int = 0
    registry: InitVar[ToolRegistry | None] = None
    session: Session = field(init=False, repr=False)

    def __post_init__(self, registry):
        validate_corpus(self.profile, self.corpus)
        if self.window_size is not None and self.window_size < 1:
            raise ValueError("Expected a positive window size")
        if self.recall < 0 or (self.recall and not self.window_size):
            raise ValueError("Recall requires a history window and a nonnegative count")
        session = Session(profile=self.profile, agentic=True, registry=registry, window_size=self.window_size,
                          structured_memory=self.structured_memory, recall=self.recall)
        object.__setattr__(self, "session", session)

    def ask(self, question: str, *, trace=False, metrics=False, task_intent=None, script=None, inbox=(),
            agent_context=None):
        return self.session.ask(question, self.corpus, self.model, trace=trace,
                                metrics=metrics, task_intent=task_intent, script=script, inbox=inbox,
                                agent_context=agent_context)
