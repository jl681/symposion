"""Immutable, recipient-specific input for one philosopher's debate stage."""

from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING

from symposion.mas.communication.messages import (
    AssignmentMessage, DebateMessage, Message, MessageKind, supporting_claims,
)
from symposion.mas.communication.response import DebateResponse

if TYPE_CHECKING:
    from symposion.mas.memory.context_budget import AnswerView


@dataclass(frozen=True)
class AgentContext:
    question: str
    agent_id: str
    round_id: int
    stage: str
    inbox: tuple[Message, ...] = ()
    fixed_passage_ids: tuple[str, ...] = ()
    controlled: bool = False
    answer_view: "AnswerView | None" = field(default=None, repr=False)

    def __post_init__(self):
        if not all(isinstance(s, str) and s.strip() for s in (self.question, self.agent_id)):
            raise ValueError("Expected a question and agent ID")
        if type(self.round_id) is not int or self.round_id < 1:
            raise ValueError("Expected a positive round ID")
        object.__setattr__(self, "inbox", tuple(self.inbox))
        object.__setattr__(self, "fixed_passage_ids", tuple(self.fixed_passage_ids))
        view = self.answer_view
        if view is not None:
            if self.controlled or replace(self, answer_view=None) != view.original:
                raise ValueError("Answer view does not match the original delivery")
            return
        if self.controlled and not self.fixed_passage_ids:
            raise ValueError("Controlled responses require fixed evidence")
        # The communication experiment controls only round two. Memory replay
        # also fixes evidence for later peer responses, with normal act rules.
        peer_replay = (self.round_id > 2 and not self.controlled and self.stage == "response"
                       and self.inbox and not self.assignment)
        if self.fixed_passage_ids and (
                (self.round_id != 2 and not peer_replay)
                or len(set(self.fixed_passage_ids)) != len(self.fixed_passage_ids)
                or not all(isinstance(key, str) and key.strip() for key in self.fixed_passage_ids)):
            raise ValueError("Fixed evidence requires distinct IDs in round two or a later peer response")
        for message in self.inbox:
            if not isinstance(message, (DebateMessage, AssignmentMessage)):
                raise ValueError("Invalid inbox message")
            if self.agent_id not in message.recipient_ids or message.round_id >= self.round_id:
                raise ValueError("Message outside the agent's visible rounds or recipients")
        if self.round_id == 1:
            if self.stage != "opening" or self.inbox:
                raise ValueError("An opening requires an empty inbox")
            return
        if self.stage == "self_critique" and self.round_id == 2 and not self.inbox:
            return
        if not self.inbox or self.inbox[-1].round_id != self.round_id - 1:
            raise ValueError("Expected a target from the preceding round")
        if self.assignment:
            if self.stage != "response" or len(self.inbox) != len(self.peers) + 1 or len(self.peers) > 1:
                raise ValueError("Expected one assignment and at most one peer opening")
            if self.peers:
                peer = self.peers[0]
                task = self.assignment.payload
                if (peer.round_id != self.assignment.round_id or
                        AssignmentMessage.from_opening(peer, self.agent_id, task.source_node,
                                                       task.challenge).payload != task):
                    raise ValueError("Chair assignment does not match the peer opening")
            return
        allowed = {
            MessageKind.OPENING: ("objection", "response"),
            MessageKind.OBJECTION: ("reply",),
            MessageKind.RESPONSE: ("response",),
        }
        if self.stage not in allowed.get(self.inbox[-1].kind, ()):
            raise ValueError("Peer stage does not match the target message")

    @property
    def eligible_claims(self):
        if self.assignment:
            return [self.assignment.payload.source_node]
        return sorted(supporting_claims(self.peers[-1].argument)) if self.peers else []

    @property
    def assignment(self) -> AssignmentMessage | None:
        return next((m for m in self.inbox if isinstance(m, AssignmentMessage)), None)

    @property
    def peers(self) -> tuple[DebateMessage, ...]:
        return tuple(m for m in self.inbox if isinstance(m, DebateMessage))

    def response_policy(self) -> DebateResponse:
        peers = self.peers
        if self.answer_view:
            first_visible = self.round_id - self.answer_view.window_size
            peers = tuple(m for m in peers if m.round_id >= first_visible)
        return DebateResponse(peers, self)

    def answer_history(self, history):
        return history[-self.answer_view.window_size:] if self.answer_view else history

    def history_window(self, session_window: int | None) -> int | None:
        """Apply the request limit without widening a stricter session window."""
        if self.answer_view is None:
            return session_window
        size = self.answer_view.window_size
        return size if session_window is None else min(size, session_window)

    def check(self, question: str, agent_id: str):
        if self.question != question or self.agent_id != agent_id:
            raise ValueError("Agent context does not match this question and recipient")
