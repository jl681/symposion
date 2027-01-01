"""Read-only question threads over one debate's committed public messages."""

from dataclasses import dataclass
from enum import Enum

from symposion.domain.argument import AddressedQuestion
from symposion.mas.communication.messages import DebateMessage
from symposion.mas.deliberation.acts import DialogueAct
from symposion.mas.memory.ownership import MemoryAccess
from symposion.mas.memory.records import ArgumentRef


class QuestionStatus(str, Enum):
    """Visible response coverage. These values make no judgment about resolution."""

    UNANSWERED = "unanswered"
    RESPONDED = "responded"
    ANSWERED = "answered"


class Resolution(str, Enum):
    OPEN = "open"
    DISPUTED = "disputed"
    RESOLVED = "resolved"


@dataclass(frozen=True)
class AnswerReview:
    """A public reaction by the original questioner to one explicit answer."""

    message_id: str
    round_id: int
    answer_id: str
    focus_ref: str
    act: DialogueAct


@dataclass(frozen=True)
class QuestionResponse:
    message_id: str
    sender_id: str
    round_id: int
    act: DialogueAct | None


@dataclass(frozen=True)
class QuestionThread:
    ref: ArgumentRef
    sender_id: str
    round_id: int
    addressed_to: str
    text: str
    responses: tuple[QuestionResponse, ...]
    clarifies: ArgumentRef | None = None
    reviews: tuple[AnswerReview, ...] = ()

    @property
    def status(self) -> QuestionStatus:
        """Only an explicit answer to this question counts, even after a follow-up."""
        if any(reply.act == DialogueAct.ANSWER_QUESTION for reply in self.responses):
            return QuestionStatus.ANSWERED
        return QuestionStatus.RESPONDED if self.responses else QuestionStatus.UNANSWERED

    @property
    def resolution(self) -> Resolution:
        # An objection to a different answer cannot revoke a prior acceptance.
        accepted = set()
        disputed = set()
        for review in self.reviews:
            if review.act == DialogueAct.ACCEPT_ANSWER:
                accepted.add(review.answer_id)
                disputed = {ref for ref in disputed if ref.message_id != review.answer_id}
            elif review.act == DialogueAct.OBJECT:
                accepted.discard(review.answer_id)
                disputed.add(ArgumentRef(review.answer_id, review.focus_ref))
            elif review.act == DialogueAct.AGREE:
                disputed.discard(ArgumentRef(review.answer_id, review.focus_ref))
        if accepted:
            return Resolution.RESOLVED
        return Resolution.DISPUTED if disputed else Resolution.OPEN


def question_threads(access: MemoryAccess, reader: str) -> tuple[QuestionThread, ...]:
    """Index explicit targets after routing has validated the committed snapshot."""
    visible = sorted(access.visible_publications(reader), key=lambda m: (m.round_id, m.id))
    return threads_from_publications(visible)


def threads_from_publications(visible: list[DebateMessage]) -> tuple[QuestionThread, ...]:
    """Use only the reader's visible messages in chronological order."""
    questions = {}
    replies: dict[ArgumentRef, list[QuestionResponse]] = {}
    answers: dict[str, ArgumentRef] = {}
    reviews: dict[ArgumentRef, list[AnswerReview]] = {}
    clarifies = {}
    for message in visible:
        if message.argument is None:
            continue
        parent = None
        # A question is always the sole focus. Clarifying a premise creates no link.
        if message.target_message_id and len(message.target_refs) == 1:
            target = ArgumentRef(message.target_message_id, message.target_refs[0])
            if target in questions:
                replies[target].append(QuestionResponse(
                    message.id, message.sender_id, message.round_id, message.act))
                if message.act == DialogueAct.ANSWER_QUESTION:
                    answers[message.id] = target
                elif message.act == DialogueAct.CLARIFY:
                    parent = target
            elif message.act in (DialogueAct.ACCEPT_ANSWER, DialogueAct.OBJECT, DialogueAct.AGREE):
                original = answers.get(target.message_id)
                if original and questions[original][0].sender_id == message.sender_id:
                    reviews.setdefault(original, []).append(AnswerReview(
                        message.id, message.round_id, target.message_id, target.ref_id, message.act))

        # A response can also ask a new question with the same local ID.
        for node in message.argument.questions:
            if isinstance(node, AddressedQuestion):
                ref = ArgumentRef(message.id, node.id)
                questions[ref] = (message, node)
                replies[ref] = []
                if parent and node.addressed_to == questions[parent][0].sender_id:
                    clarifies[ref] = parent

    return tuple(QuestionThread(ref, message.sender_id, message.round_id, node.addressed_to,
                                node.text, tuple(replies[ref]), clarifies.get(ref),
                                tuple(reviews.get(ref, ())))
                 for ref, (message, node) in questions.items())
