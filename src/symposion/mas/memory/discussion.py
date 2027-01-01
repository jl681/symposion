"""Public evidence of progress, scoped to a reader and a committed round."""

from dataclasses import dataclass

from symposion.mas.communication.messages import DebateMessage
from symposion.mas.deliberation.acts import DialogueAct
from symposion.mas.memory.ownership import MemoryAccess
from symposion.mas.memory.questions import QuestionThread, threads_from_publications
from symposion.mas.memory.records import ArgumentRef


@dataclass(frozen=True)
class Disagreement:
    """Active objections to one point, including counter-objections in that exchange."""

    focus: ArgumentRef
    objection_ids: tuple[str, ...]
    persistent: bool


@dataclass(frozen=True)
class DiscussionState:
    questions: tuple[QuestionThread, ...]
    disagreements: tuple[Disagreement, ...]

    def original_question(self, answer: DebateMessage, reader: str) -> QuestionThread | None:
        """Only the asker can confirm that this particular answer was sufficient."""
        if answer.act != DialogueAct.ANSWER_QUESTION:
            return None
        return next((q for q in self.questions if q.sender_id == reader
                     and q.ref.message_id == answer.target_message_id
                     and answer.target_refs == (q.ref.ref_id,)
                     and any(r.message_id == answer.id and r.act == DialogueAct.ANSWER_QUESTION
                             for r in q.responses)), None)

    def question_progress(self, message_id: str, ref_id: str) -> dict:
        """Compact public context for one question, including replies to clarification requests."""
        focus = ArgumentRef(message_id, ref_id)
        original = next(q for q in self.questions if q.ref == focus)
        clarifications = [dict(message_id=q.ref.message_id, ref_id=q.ref.ref_id,
                               text=q.text, status=q.status, resolution=q.resolution)
                          for q in self.questions if q.clarifies == focus]
        return dict(status=original.status, resolution=original.resolution, clarifications=clarifications)


def _disagreements(visible: list[DebateMessage]) -> tuple[Disagreement, ...]:
    # An agreement with a different premise does not withdraw an objection.
    active: dict[tuple[str, ArgumentRef], list[DebateMessage]] = {}
    seen = set()
    for message in visible:
        if message.target_message_id in seen and len(message.target_refs) == 1:
            focus = ArgumentRef(message.target_message_id, message.target_refs[0])
            key = message.sender_id, focus
            if message.act == DialogueAct.OBJECT:
                active.setdefault(key, []).append(message)
            elif message.act == DialogueAct.AGREE:
                active.pop(key, None)
            elif message.act == DialogueAct.ACCEPT_ANSWER:
                for actor, ref in tuple(active):
                    if actor == message.sender_id and ref.message_id == focus.message_id:
                        del active[actor, ref]
        seen.add(message.id)

    # Group only explicit links. Recompute roots after withdrawals so that a
    # remaining counter-objection still points to its own evidence.
    roots: dict[str, ArgumentRef] = {}
    groups: dict[ArgumentRef, list[DebateMessage]] = {}
    for message in sorted((m for group in active.values() for m in group),
                          key=lambda m: (m.round_id, m.id)):
        focus = ArgumentRef(message.target_message_id, message.target_refs[0])
        root = roots.get(focus.message_id, focus)
        roots[message.id] = root
        groups.setdefault(root, []).append(message)
    return tuple(Disagreement(ref, tuple(m.id for m in messages),
                              len({m.round_id for m in messages}) > 1)
                 for ref, messages in groups.items())


def discussion_state(access: MemoryAccess, reader: str) -> DiscussionState:
    visible = sorted(access.visible_publications(reader), key=lambda m: (m.round_id, m.id))
    return DiscussionState(threads_from_publications(visible), _disagreements(visible))
