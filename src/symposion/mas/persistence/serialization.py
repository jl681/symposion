"""Versioned JSON payloads for private turns, publications and round decisions."""

import json
from dataclasses import asdict, dataclass, field

from symposion.agent.actions import StructuredAnswer
from symposion.domain.argument import ARGUMENT_SCHEMA_VERSION, Argument, NodeRole
from symposion.domain.turn import Answer, Turn
from symposion.mas.communication.messages import (
    AssignmentMessage, ChairResult, DebateMessage, build_inbox, decode_message, validate_response_act,
    validate_target_refs,
)
from symposion.mas.deliberation.acts import ActDecision, DialogueAct
from symposion.mas.deliberation.beliefs import Belief, Revision, _proposal, initialize
from symposion.mas.deliberation.targets import TargetSelection
from symposion.mas.deliberation.termination import RELATIONS, RoundDecision, _parse
from symposion.mas.deliberation.understanding import PeerReading
from symposion.mas.memory.retrieval_trace import RetrievalTrace
from symposion.mas.runtime import StageResult


@dataclass(frozen=True)
class PrivateTurn:
    question: str
    result: StageResult
    beliefs_after: tuple[Belief, ...] | None = None
    retrieval_trace: RetrievalTrace | None = None
    target_selection: TargetSelection | None = field(default=None, repr=False)

    def __post_init__(self):
        if not isinstance(self.question, str) or not self.question.strip():
            raise ValueError("Expected a debate question")
        if self.result.error is not None or not isinstance(self.result.answer, Answer):
            raise ValueError("Only completed turns can be checkpointed")
        if self.target_selection is not None:
            reading = self.result.reading
            if (reading is None or self.result.decision is None
                    or self.target_selection.target_message_id != reading.message_id):
                raise ValueError("Target selection differs from peer reading")

    @property
    def turn(self):
        return Turn(self.question, self.result.answer)


_TYPES = {PrivateTurn: "turn", DebateMessage: "message", AssignmentMessage: "assignment",
          ChairResult: "chair", RoundDecision: "termination"}


def dumps(state) -> str:
    """Keep each private turn separate from the public message payload."""
    if type(state) not in _TYPES:
        raise ValueError("Unsupported debate state")
    payload = asdict(state)
    version = 1
    if isinstance(state, PrivateTurn):
        # V1 includes responses recorded before we retained the private choice.
        if state.target_selection is None:
            del payload["target_selection"]
        else:
            version = 2
    return json.dumps(dict(version=version, argument_version=ARGUMENT_SCHEMA_VERSION,
                           kind=_TYPES[type(state)], payload=payload),
                      ensure_ascii=False, allow_nan=False, sort_keys=True)


def _object(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate JSON field")
    return result


def _strings(*values):
    if not all(isinstance(v, str) and v.strip() for v in values):
        raise ValueError("Expected nonempty state strings")


def _answer(data):
    citations = data["citations"]
    if not isinstance(citations, list) or (not citations and "argument" not in data):
        raise ValueError("Expected citations")
    _strings(*citations)
    fields = dict(data, citations=tuple(citations))
    if "argument" in fields:
        if any(fields[k] != "" for k in ("application", "clarification", "interpretation")):
            raise ValueError("Unexpected structured answer text")
        fields["argument"] = Argument.from_dict(fields["argument"])
        return StructuredAnswer(**fields)
    _strings(fields["interpretation"])
    if not all(isinstance(fields[k], str) for k in ("application", "clarification")):
        raise ValueError("Invalid answer text")
    return Answer(**fields)


def _beliefs(rows):
    if not isinstance(rows, list):
        raise ValueError("Expected a belief snapshot")
    beliefs = []
    for row in rows:
        belief = Belief(**dict(row, role=NodeRole(row["role"])))
        _strings(belief.id, belief.claim, belief.source_message, belief.source_ref)
        if type(belief.active) is not bool or belief.role not in (NodeRole.THESIS, NodeRole.ASSUMPTION):
            raise ValueError("Invalid belief")
        beliefs.append(belief)
    if len({b.id for b in beliefs}) != len(beliefs):
        raise ValueError("Duplicate belief")
    return tuple(beliefs)


def decode_revision(item, reading):
    """Reconstruct a proposal against the selected reading, before publication."""
    before = _beliefs(item["before"])
    if item["operation"] is None:
        if any(b.active for b in before):
            raise ValueError("Missing active belief revision")
        return Revision(before, "", None, "", "No active claims",
                        reading.message_id, reading.focus_ref)
    args = {k: item[k] for k in ("belief_id", "operation", "statement", "reason")}
    return _proposal(args, before, reading)


def _publication(actor, answer, messages, reading):
    current = [m for m in messages if m.sender_id == actor and m.round_id == messages[-1].round_id]
    if len(current) != 1:
        raise ValueError("Expected one current publication for the speaker")
    message = current[0]
    if message.passage_ids != answer.citations:
        raise ValueError("Private citations differ from publication")
    if isinstance(answer, StructuredAnswer):
        if (message.argument != answer.argument or message.target_refs != answer.target_refs
                or message.endorsed_refs != answer.endorsed_refs):
            raise ValueError("Private argument differs from publication")
    else:
        body = "\n\n".join(filter(None, (answer.interpretation, answer.application, answer.clarification)))
        if message.argument is not None or message.body != body:
            raise ValueError("Private answer differs from publication")
    if message.target_message_id:
        target = next((m for m in messages if m.id == message.target_message_id), None)
        if target is None or actor not in target.recipient_ids or target.round_id >= message.round_id:
            raise ValueError("Invalid publication target")
        if message.argument:
            validate_target_refs(message.target_refs, target, reader_id=actor if reading else None)
    return message


def _private(data, messages, previous):
    raw = data["result"]
    actor = raw["agent_id"]
    _strings(actor)
    if not isinstance(raw["metrics"], dict) or raw["metrics"].get("agent_id", actor) != actor:
        raise ValueError("Invalid stage metrics")
    answer = _answer(raw["answer"])
    reading = PeerReading(**raw["reading"]) if raw["reading"] is not None else None
    decision = revision = beliefs = None
    current = _publication(actor, answer, messages, reading) if messages else None
    if not answer.citations and (current is None or reading is None or not current.act):
        raise ValueError("Missing peer exchange for a dialogue reply")
    if reading is not None:
        _strings(reading.thesis, reading.reason)
        if not isinstance(reading.qualifications, str) or not isinstance(reading.uncertainty, str):
            raise ValueError("Invalid reading fields")
        target = next((m for m in messages if m.id == reading.message_id), None)
        if (target is None or current.target_message_id != target.id
                or target.round_id >= current.round_id or current.target_refs != (reading.focus_ref,)):
            raise ValueError("Invalid reading target")
        reading.check(actor, target)
    if raw["decision"] is not None:
        item = raw["decision"]
        decision = ActDecision(**dict(item, act=DialogueAct(item["act"])))
        _strings(decision.reason, decision.goal)
        if reading is None or current.act != decision.act:
            raise ValueError("Invalid dialogue act")
    elif current and current.act:
        raise ValueError("Missing dialogue act")
    if raw["revision"] is not None:
        if decision is None or previous is None:
            raise ValueError("Revision requires a decision and previous beliefs")
        revision = decode_revision(raw["revision"], reading)
        beliefs = revision.apply(previous, current)
    elif previous is not None:
        raise ValueError("Missing revision for existing beliefs")
    elif data["beliefs_after"] is not None:
        if current is None or current.round_id != 1 or current.argument is None:
            raise ValueError("Expected an opening for initial beliefs")
        beliefs = initialize(current)
    if decision is not None:
        validate_response_act(decision.act, target, reading.focus_ref, answer.argument, revision=revision)
    result = StageResult(actor, answer, raw["error"], raw["metrics"], reading, decision, revision)
    trace = data.setdefault("retrieval_trace", None)  # Older turns did not capture packing decisions.
    choice = data.get("target_selection")
    return PrivateTurn(data["question"], result, beliefs,
                       RetrievalTrace.from_dict(trace) if trace is not None else None,
                       TargetSelection(**choice) if choice is not None else None)


def _termination(data, messages):
    assessment = None
    if data["assessment"] is not None:
        if not messages or any(m.argument is None for m in messages):
            raise ValueError("Progress requires public arguments")
        assessment = _parse(data["assessment"], messages, recorded=True)
    stop = data["stop_reason"]
    if stop not in (None, "max_rounds", "agent_failure") and (
            not assessment or stop != assessment.status or stop not in set(RELATIONS.values()) - {"continue"}):
        raise ValueError("Invalid stop reason")
    if assessment and stop in ("agent_failure", "max_rounds"):
        raise ValueError("Unexpected assessment for a forced stop")
    for key in ("question_for_user", "policy_reason", "error", "rejected_finish_reason"):
        if data[key] is not None and not isinstance(data[key], str):
            raise ValueError("Invalid decision text")
    if data["metrics"] is not None and not isinstance(data["metrics"], dict):
        raise ValueError("Invalid progress metrics")
    if not isinstance(data["rejected_calls"], list) or not all(
            isinstance(call, dict) for call in data["rejected_calls"]):
        raise ValueError("Invalid rejected calls")
    return RoundDecision(**dict(data, assessment=assessment, rejected_calls=tuple(data["rejected_calls"])))


def loads(text: str, expected: type, *, messages=(), previous_beliefs=None):
    """Pass ordered public debate messages through the current round for reference checks.

    Chair plans use opening messages. Private turns without a publication use
    an empty sequence. Revisions require the author's preceding belief snapshot.
    """
    try:
        envelope = json.loads(text, object_pairs_hook=_object)
        versions = (1, 2) if expected is PrivateTurn else (1,)
        if (envelope["kind"] != _TYPES[expected] or envelope["version"] not in versions
                or envelope["argument_version"] != ARGUMENT_SCHEMA_VERSION):
            raise ValueError("Unexpected debate state type or version")
        raw = envelope["payload"]
        if expected is PrivateTurn and envelope["version"] == 2 and not raw.get("target_selection"):
            raise ValueError("Missing target selection")
        # Pre-endorsement checkpoints contain no explicit commitments.
        if expected is DebateMessage:
            raw.setdefault("endorsed_refs", [])
        elif expected is PrivateTurn and "argument" in raw["result"]["answer"]:
            raw["result"]["answer"].setdefault("endorsed_refs", [])
        messages = tuple(messages)
        if not all(isinstance(m, DebateMessage) for m in messages) or (
                len({m.id for m in messages}) != len(messages)
                or any(a.round_id > b.round_id for a, b in zip(messages, messages[1:]))):
            raise ValueError("Expected unique publications in round order")
        if expected is PrivateTurn:
            state = _private(raw, messages, previous_beliefs)
        elif expected is RoundDecision:
            state = _termination(raw, messages)
        elif expected is ChairResult:
            tasks = tuple(decode_message(m) for m in raw["messages"])
            if (raw["error"] is not None or not messages or len(tasks) != len(messages)
                    or not all(isinstance(m, AssignmentMessage) for m in tasks)
                    or not isinstance(raw["metrics"], dict)):
                raise ValueError("Expected a completed chair plan")
            _strings(raw["reason"])
            topology = "hybrid" if len(messages[0].recipient_ids) > 1 else "centralized"
            build_inbox("chair", messages + tasks, round_id=messages[-1].round_id + 1,
                        topology=topology)
            state = ChairResult(**dict(raw, messages=tasks))
        else:
            state = decode_message(raw)
        # Compare derived state too, including graph IDs, revision output and progress status.
        if dumps(state) != json.dumps(envelope, ensure_ascii=False, allow_nan=False, sort_keys=True):
            raise ValueError("Inconsistent or unexpected debate state fields")
        return state
    except (KeyError, TypeError, AttributeError, IndexError) as exc:
        raise ValueError("Malformed debate state") from exc
