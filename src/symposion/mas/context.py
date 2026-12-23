"""Immutable, recipient-specific input for one philosopher's debate stage."""

from dataclasses import dataclass

from symposion.mas.messages import AssignmentMessage, DebateMessage, Message, MessageKind


@dataclass(frozen=True)
class AgentContext:
    question: str
    agent_id: str
    round_id: int
    stage: str
    inbox: tuple[Message, ...] = ()

    def __post_init__(self):
        if not all(isinstance(s, str) and s.strip() for s in (self.question, self.agent_id)):
            raise ValueError("Expected a question and agent ID")
        if type(self.round_id) is not int or self.round_id < 1:
            raise ValueError("Expected a positive round ID")
        object.__setattr__(self, "inbox", tuple(self.inbox))
        for message in self.inbox:
            if not isinstance(message, (DebateMessage, AssignmentMessage)):
                raise ValueError("Invalid inbox message")
            if self.agent_id not in message.recipient_ids or message.round_id >= self.round_id:
                raise ValueError("Message outside the agent's visible rounds or recipients")
        if self.round_id == 1:
            if self.stage != "opening" or self.inbox:
                raise ValueError("An opening requires an empty inbox")
            return
        if not self.inbox or self.inbox[-1].round_id != self.round_id - 1:
            raise ValueError("Expected a target from the preceding round")
        if any(isinstance(m, AssignmentMessage) for m in self.inbox):
            if len(self.inbox) != 1 or self.stage != "response":
                raise ValueError("Expected an isolated chair assignment for a response")
            return
        allowed = {
            MessageKind.OPENING: ("objection", "response"),
            MessageKind.OBJECTION: ("reply",),
            MessageKind.RESPONSE: ("response",),
        }
        if self.stage not in allowed.get(self.inbox[-1].kind, ()):
            raise ValueError("Peer stage does not match the target message")

    @property
    def assignment(self) -> AssignmentMessage | None:
        if self.inbox and isinstance(self.inbox[0], AssignmentMessage):
            return self.inbox[0]
        return None

    @property
    def peers(self) -> tuple[DebateMessage, ...]:
        return tuple(m for m in self.inbox if isinstance(m, DebateMessage))

    def check(self, question: str, agent_id: str):
        if self.question != question or self.agent_id != agent_id:
            raise ValueError("Agent context does not match this question and recipient")
