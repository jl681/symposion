"""Immutable, recipient-specific input for one philosopher's debate stage."""

from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING

from symposion.domain.profile import is_agent_identifier
from symposion.mas.communication.messages import (
    AssignmentMessage, DebateMessage, Message, MessageKind, eligible_focus_refs, supporting_claims,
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
    question_peer_id: str | None = None
    target_message_id: str | None = None
    # The questioner's own wording may fall outside a one-round answer window.
    accepted_question: str | None = None
    act_responses: bool = False
    relaxed_graph: bool = False
    separate_revision: bool = False

    def __post_init__(self):
        if not all(isinstance(s, str) and s.strip() for s in (self.question, self.agent_id)):
            raise ValueError("Expected a question and agent ID")
        if type(self.round_id) is not int or self.round_id < 1:
            raise ValueError("Expected a positive round ID")
        object.__setattr__(self, "inbox", tuple(self.inbox))
        object.__setattr__(self, "fixed_passage_ids", tuple(self.fixed_passage_ids))
        if type(self.relaxed_graph) is not bool or (
                self.relaxed_graph and not (self.act_responses and self.target_message_id)):
            raise ValueError("Relaxed graphs require an act-aware response to a fixed peer target")
        if type(self.separate_revision) is not bool or (self.separate_revision and (
                self.relaxed_graph or not self.act_responses or not self.target_message_id
                or not self.fixed_passage_ids or self.answer_view is not None)):
            raise ValueError("Separate revisions require a fixed peer, strict graph and frozen evidence")
        if type(self.act_responses) is not bool or (self.act_responses and (
                self.stage != "response" or not self.question_peer_id or self.controlled or self.assignment)):
            raise ValueError("Act-aware replies require a direct response with an identified peer")
        if self.accepted_question is not None and (
                not isinstance(self.accepted_question, str) or not self.accepted_question.strip()
                or self.stage != "response" or not self.target or self.target.act != "answer_question"):
            raise ValueError("Expected an original question and its answer")
        if self.question_peer_id is not None and (
                not is_agent_identifier(self.question_peer_id)
                or self.question_peer_id in {self.agent_id, "chair", "user", "all"}
                or self.controlled or self.assignment
                or any(m.sender_id != self.question_peer_id for m in self.peers)):
            raise ValueError("Invalid question peer for a direct debate")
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
        if self.target_message_id is not None:
            target = self.target
            if (self.stage != "response" or self.assignment or self.controlled
                    or target.kind not in (MessageKind.OPENING, MessageKind.RESPONSE)
                    or target.argument is None or not eligible_focus_refs(target, self.agent_id)):
                raise ValueError("Ineligible peer target for this stage")
        if self.round_id == 1:
            if self.stage != "opening" or self.inbox:
                raise ValueError("An opening requires an empty inbox")
            return
        if self.stage == "self_critique" and self.round_id == 2 and not self.inbox:
            return
        if not self.inbox or self.inbox[-1].round_id != self.round_id - 1:
            raise ValueError("Expected a delivery from the preceding round")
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
            raise ValueError("Peer stage does not match the preceding delivery")

    @property
    def target(self) -> DebateMessage | None:
        """Resolve a selection against the original delivery, before windowing."""
        peers = self.peers
        if self.target_message_id is None:
            return peers[-1] if peers else None
        matches = [m for m in peers if m.id == self.target_message_id]
        if len(matches) != 1:
            raise ValueError("Expected one selected message in the speaker's inbox")
        return matches[0]

    @property
    def eligible_claims(self):
        if self.assignment:
            return [self.assignment.payload.source_node]
        target = self.target
        return sorted(supporting_claims(target.argument)) if target else []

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
            peers = tuple(m for m in peers if m.round_id >= first_visible or m.id == self.target_message_id)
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
