"""Structured messages and deterministic inbox construction."""

from dataclasses import dataclass
from enum import Enum
from typing import Iterable

from symposion.mas.acts import DialogueAct
from symposion.mas.argument import Argument, NodeRole, is_argument_id


class MessageKind(str, Enum):
    OPENING = "opening"
    OBJECTION = "objection"
    REPLY = "reply"
    RESPONSE = "response"


def allowed_target_refs(argument: Argument):
    """Both fixed debate responses address supporting claims or inference steps."""
    claims = {node.id for node in argument.nodes
              if node.role in (NodeRole.PREMISE, NodeRole.ASSUMPTION)}
    return claims | {step.id for step in argument.inferences}


def validate_target_refs(refs, target: "DebateMessage"):
    """Check structured target references against the target message's graph."""
    refs = tuple(refs)
    if not refs:
        raise ValueError("A structured response must target a node or inference")
    if any(not is_argument_id(ref) for ref in refs):
        raise ValueError("Invalid target reference")
    if len(set(refs)) != len(refs):
        raise ValueError("Duplicate target references")
    if target.argument is None:
        raise ValueError("Target message has no structured argument")
    unknown = [ref for ref in refs if ref not in target.argument.ref_ids]
    if unknown:
        raise ValueError(f"Unknown target reference: {', '.join(unknown)}")
    if not set(refs) <= allowed_target_refs(target.argument):
        raise ValueError("Target a premise, assumption or inference only")


@dataclass(frozen=True)
class DebateMessage:
    id: str
    round_id: int
    sender_id: str
    recipient_ids: tuple[str, ...]
    kind: MessageKind
    body: str
    target_message_id: str | None = None
    passage_ids: tuple[str, ...] = ()
    target_refs: tuple[str, ...] = ()
    argument: Argument | None = None
    act: DialogueAct | None = None

    def __post_init__(self):
        object.__setattr__(self, "kind", MessageKind(self.kind))
        for field in ("recipient_ids", "passage_ids", "target_refs"):
            values = getattr(self, field)
            if not isinstance(values, (tuple, list)) or any(
                    not isinstance(v, str) or not v.strip() for v in values):
                raise ValueError(f"Invalid {field}")
            values = tuple(values)
            if field == "target_refs" and len(set(values)) != len(values):
                raise ValueError(f"{field} must be distinct")
            object.__setattr__(self, field, values)
        if self.target_refs and any(not is_argument_id(ref) for ref in self.target_refs):
            raise ValueError("Invalid target reference")
        argument = self.argument
        if argument is not None and not isinstance(argument, Argument):
            if isinstance(argument, dict):
                argument = Argument.from_dict(argument)
            else:
                raise ValueError("Invalid argument structure")
            object.__setattr__(self, "argument", argument)
        if self.kind is MessageKind.RESPONSE:
            if self.round_id not in (2, 3) or argument is None or len(self.target_refs) != 1:
                raise ValueError("Expected one structured focus for a dialogue response")
            object.__setattr__(self, "act", DialogueAct(self.act))
        elif self.act is not None:
            raise ValueError("Only a dialogue response may carry an act")
        if not all(isinstance(v, str) and v.strip() for v in (self.id, self.sender_id, self.body)):
            raise ValueError("Message requires an ID, sender and body")
        if type(self.round_id) is not int or self.round_id < 1:
            raise ValueError("round_id must be a positive integer")
        if not self.recipient_ids or len(set(self.recipient_ids)) != len(self.recipient_ids):
            raise ValueError("Message requires distinct recipients")
        if self.sender_id in self.recipient_ids:
            raise ValueError("A message cannot target its sender")
        if self.kind is MessageKind.OPENING and self.target_message_id is not None:
            raise ValueError("An opening cannot target another message")
        if self.kind is not MessageKind.OPENING and (
                not isinstance(self.target_message_id, str) or not self.target_message_id.strip()):
            raise ValueError("A response must target an earlier message")
        if self.argument is not None:
            if self.body != self.argument.render():
                raise ValueError("Structured message body must match the rendered argument")
            if self.passage_ids != self.argument.passage_ids:
                raise ValueError("Structured message citations must match node citations")
            if self.kind is MessageKind.OPENING and self.target_refs:
                raise ValueError("An opening cannot target another message")
            if self.kind is not MessageKind.OPENING and not self.target_refs:
                raise ValueError("A structured response must target a node or inference")
        elif self.target_refs:
            raise ValueError("Target references require a structured argument")


def build_inbox(recipient_id: str, completed: Iterable[DebateMessage], *, round_id: int):
    """Return only addressed messages from strictly earlier completed rounds."""
    if type(round_id) is not int or round_id < 1:
        raise ValueError("round_id must be a positive integer")
    messages = tuple(completed)
    ids = [message.id for message in messages]
    if len(ids) != len(set(ids)):
        raise ValueError("Completed messages must have unique IDs")
    visible = tuple(message for message in messages
                    if message.round_id < round_id and recipient_id in message.recipient_ids)
    by_id = {message.id: message for message in messages}
    for message in visible:
        if message.kind == MessageKind.OPENING:
            continue
        target = by_id.get(message.target_message_id)
        expected = (MessageKind.OPENING if message.kind == MessageKind.OBJECTION
                    else MessageKind.OBJECTION)
        if message.kind is MessageKind.RESPONSE:
            expected = MessageKind.OPENING if message.round_id == 2 else MessageKind.RESPONSE
            if target is None or target.round_id != message.round_id - 1:
                raise ValueError("Expected a response to the previous round")
        if (target is None or target.round_id >= message.round_id or target.kind != expected
                or message.sender_id not in target.recipient_ids
                or recipient_id not in (target.sender_id, *target.recipient_ids)):
            raise ValueError("Invalid or inaccessible message target")
        if message.target_refs:
            try:
                validate_target_refs(message.target_refs, target)
            except ValueError as exc:
                raise ValueError("Invalid or inaccessible message target") from exc
    return tuple(sorted(visible, key=lambda message: (message.round_id, message.id)))
