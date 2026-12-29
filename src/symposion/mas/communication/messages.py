"""Structured messages and deterministic inbox construction."""

from dataclasses import asdict, dataclass
from enum import Enum
from typing import Iterable

from symposion.mas.deliberation.acts import DialogueAct
from symposion.domain.argument import Argument, NodeRole, is_argument_id


class MessageKind(str, Enum):
    OPENING = "opening"
    OBJECTION = "objection"
    REPLY = "reply"
    RESPONSE = "response"
    ASSIGNMENT = "assignment"


def supporting_claims(argument: Argument):
    return {node.id for node in argument.nodes
            if node.role in (NodeRole.PREMISE, NodeRole.ASSUMPTION)}


def allowed_target_refs(argument: Argument):
    """Both fixed debate responses address supporting claims or inference steps."""
    return supporting_claims(argument) | {step.id for step in argument.inferences}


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
class MessageEnvelope:
    id: str
    round_id: int
    sender_id: str
    recipient_ids: tuple[str, ...]
    kind: MessageKind

    def __post_init__(self):
        object.__setattr__(self, "kind", MessageKind(self.kind))
        if not all(isinstance(v, str) and v.strip() for v in (self.id, self.sender_id)):
            raise ValueError("Message requires an ID and sender")
        if type(self.round_id) is not int or self.round_id < 1:
            raise ValueError("round_id must be a positive integer")
        recipients = self.recipient_ids
        if not isinstance(recipients, (tuple, list)) or not recipients or any(
                not isinstance(v, str) or not v.strip() for v in recipients):
            raise ValueError("Invalid recipient_ids")
        if len(set(recipients)) != len(recipients):
            raise ValueError("Message requires distinct recipients")
        if self.sender_id in recipients:
            raise ValueError("A message cannot target its sender")
        object.__setattr__(self, "recipient_ids", tuple(recipients))


@dataclass(frozen=True)
class DebateMessage(MessageEnvelope):
    body: str
    target_message_id: str | None = None
    passage_ids: tuple[str, ...] = ()
    target_refs: tuple[str, ...] = ()
    argument: Argument | None = None
    act: DialogueAct | None = None
    endorsed_refs: tuple[str, ...] = ()

    def __post_init__(self):
        super().__post_init__()
        if self.kind is MessageKind.ASSIGNMENT or self.sender_id == "chair":
            raise ValueError("Expected a participant contribution")
        for field in ("passage_ids", "target_refs", "endorsed_refs"):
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
            if type(self.round_id) is not int or self.round_id < 2 or argument is None or len(self.target_refs) != 1:
                raise ValueError("Expected one structured focus for a dialogue response")
            object.__setattr__(self, "act", DialogueAct(self.act))
        elif self.act is not None:
            raise ValueError("Only a dialogue response may carry an act")
        if not isinstance(self.body, str) or not self.body.strip():
            raise ValueError("Message requires a body")
        if self.kind is MessageKind.OPENING and self.target_message_id is not None:
            raise ValueError("An opening cannot target another message")
        if self.kind is not MessageKind.OPENING and (
                not isinstance(self.target_message_id, str) or not self.target_message_id.strip()):
            raise ValueError("A response must target an earlier message")
        if self.argument is not None:
            self.argument.validate_endorsements(self.endorsed_refs)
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
        elif self.endorsed_refs:
            raise ValueError("Endorsements require a structured argument")

    @staticmethod
    def response_policy(inbox):
        """Support callers passing peer messages without an AgentContext."""
        from symposion.mas.communication.response import DebateResponse

        return DebateResponse(tuple(inbox))

    @property
    def payload(self) -> Argument | str:
        return self.argument if self.argument is not None else self.body


CHALLENGES = {
    "scope": "Under which conditions does the selected claim hold or fail?",
    "assumption": "Which unstated assumption does the selected claim depend on?",
    "counterexample": "Can you give a counterexample to the selected claim?",
    "evidence": "How does evidence from your own texts bear on the selected claim?",
}


@dataclass(frozen=True)
class Assignment:
    recipient: str
    source_message: str
    source_node: str
    excerpt: str
    challenge: str

    def __post_init__(self):
        if (not all(isinstance(v, str) and v.strip() for v in
                    (self.recipient, self.source_message, self.excerpt, self.challenge))
                or not is_argument_id(self.source_node) or self.challenge not in CHALLENGES):
            raise ValueError("Invalid assignment payload")


@dataclass(frozen=True)
class AssignmentMessage(MessageEnvelope):
    payload: Assignment

    def __post_init__(self):
        super().__post_init__()
        if (self.kind is not MessageKind.ASSIGNMENT or self.sender_id != "chair"
                or not isinstance(self.payload, Assignment)
                or self.recipient_ids != (self.payload.recipient,)):
            raise ValueError("Expected a chair assignment to exactly one matching recipient")

    @classmethod
    def from_opening(cls, opening: DebateMessage, recipient: str, node_id: str, challenge: str):
        """Copy the selected public claim from the opening, never from model output."""
        if (opening.kind is not MessageKind.OPENING or opening.argument is None
                or "chair" not in opening.recipient_ids or recipient == opening.sender_id):
            raise ValueError("Expected a peer opening addressed to the chair")
        node = next((n for n in opening.argument.nodes if n.id == node_id), None)
        if node is None or node.role is NodeRole.QUESTION:
            raise ValueError("Expected a claim in the selected opening")
        task = Assignment(recipient, opening.id, node.id, node.text, challenge)
        return cls(f"{opening.round_id}-chair-{recipient}", opening.round_id, "chair",
                   (recipient,), MessageKind.ASSIGNMENT, task)


Message = DebateMessage | AssignmentMessage


@dataclass(frozen=True)
class ChairResult:
    """Recorded assignments and usage, also readable without running a Chair."""

    messages: tuple[AssignmentMessage, ...]
    reason: str
    metrics: dict
    error: str | None = None

    @property
    def assignments(self):
        return tuple(message.payload for message in self.messages)

    def transcript(self):
        return dict(assignments=[asdict(task) for task in self.assignments],
                    reason=self.reason, metrics=self.metrics, error=self.error)


def decode_message(data: dict) -> Message:
    """Restore an envelope from JSON, including legacy participant messages."""
    if not isinstance(data, dict):
        raise ValueError("Expected a message object")
    try:
        if data.get("kind") == MessageKind.ASSIGNMENT:
            fields = dict(data)
            fields["payload"] = Assignment(**fields["payload"])
            return AssignmentMessage(**fields)
        return DebateMessage(**data)
    except (KeyError, TypeError) as exc:
        raise ValueError("Invalid message fields") from exc


def _check_chaired(by_id, hybrid):
    """Only structured openings go to the chair. Only verified claims go back."""
    speakers = {(m.round_id, m.sender_id) for m in by_id.values() if isinstance(m, DebateMessage)}
    assigned = set()
    for message in by_id.values():
        if isinstance(message, DebateMessage):
            expected = {"chair"}
            if hybrid:
                expected.update(key for n, key in speakers if n == message.round_id and key != message.sender_id)
                if len(expected) != 2:
                    raise ValueError("Hybrid requires two speakers")
            if (message.kind is not MessageKind.OPENING or message.argument is None
                    or set(message.recipient_ids) != expected):
                raise ValueError("Invalid chaired opening or recipients")
            continue
        task = message.payload
        source = by_id.get(task.source_message)
        if not isinstance(source, DebateMessage) or source.round_id != message.round_id:
            raise ValueError("Missing or wrong-round assignment source")
        expected = AssignmentMessage.from_opening(
            source, task.recipient, task.source_node, task.challenge)
        if task != expected.payload:
            raise ValueError("Assignment excerpt differs from its source")
        key = (message.round_id, task.recipient)
        if key not in speakers:
            raise ValueError("Assignment recipient has no opening in this round")
        if key in assigned:
            raise ValueError("Multiple chair assignments for one recipient in a round")
        assigned.add(key)


def build_inbox(recipient_id: str, completed: Iterable[Message], *, round_id: int,
                topology: str = "decentralized") -> tuple[Message, ...]:
    """Project a completed snapshot onto one recipient at the next round boundary."""
    if type(round_id) is not int or round_id < 1:
        raise ValueError("round_id must be a positive integer")
    if topology not in ("decentralized", "centralized", "hybrid"):
        raise ValueError("Unsupported inbox topology")
    messages = tuple(completed)
    if any(not isinstance(m, (DebateMessage, AssignmentMessage)) for m in messages):
        raise ValueError("Expected a debate or assignment message")
    by_id = {m.id: m for m in messages if m.round_id < round_id}
    if len({m.id for m in messages}) != len(messages):
        raise ValueError("Completed messages must have unique IDs")
    visible = tuple(sorted((m for m in by_id.values() if recipient_id in m.recipient_ids),
                           key=lambda m: (m.round_id, m.id)))
    if topology in ("centralized", "hybrid"):
        _check_chaired(by_id, topology == "hybrid")
    else:
        if any(not isinstance(m, DebateMessage) or "chair" in m.recipient_ids
               for m in by_id.values()):
            raise ValueError("Decentralized exchange permits only peer messages")
        _check_peer_targets(recipient_id, visible, by_id)
    return visible


def _check_peer_targets(recipient_id, visible, by_id):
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
