"""Count observable events in committed two-speaker exchanges."""

from collections import Counter
from dataclasses import asdict

from symposion.mas.communication.messages import MessageKind
from symposion.mas.deliberation.acts import DialogueAct
from symposion.mas.memory.discussion import discussion_state
from symposion.mas.memory.ownership import MemoryAccess
from symposion.mas.memory.questions import QuestionStatus, Resolution
from symposion.mas.memory.records import ArgumentRef

from ..shared.costs import ratio


def measure(access: MemoryAccess) -> dict:
    """Use the same public threads as the runtime. Each complete round has both speakers."""
    if access.topology != "decentralized" or len(access.agents) != 2:
        raise ValueError("Dialogue metrics require a two-speaker decentralized debate")
    messages = sorted(access.completed, key=lambda m: (m.round_id, m.id))
    last = access.next_round - 1
    slots = {(m.round_id, m.sender_id) for m in messages}
    if len(messages) != 2 * last or len(slots) != len(messages):
        raise ValueError("Expected complete dialogue rounds")
    state = discussion_state(access, access.agents[0])
    threads = {q.ref: q for q in state.questions}
    questions, replies = [], []
    seen_questions, seen_links = {}, {}
    for m in messages:
        kind = MessageKind.OPENING if m.round_id == 1 else MessageKind.RESPONSE
        if (m.kind != kind or m.argument is None
                or set(m.recipient_ids) != set(access.agents) - {m.sender_id}):
            raise ValueError("Expected structured openings and direct peer responses")
        for node in m.argument.questions:
            ref = ArgumentRef(m.id, node.id)
            thread = threads.get(ref)
            audience = None if thread is None else thread.addressed_to
            scope = "unaddressed" if audience is None else "direct"
            if audience in ("all", "user"):
                scope = audience
            key = (m.sender_id, audience, " ".join(node.text.casefold().split()))
            repeated = seen_questions.setdefault(key, ref)
            responses = thread.responses if thread else ()
            answers = [r for r in responses if r.act == DialogueAct.ANSWER_QUESTION]
            questions.append(dict(
                **asdict(ref), round_id=m.round_id, sender_id=m.sender_id,
                scope=scope, addressed_to=audience, last_round=m.round_id == last,
                opportunity=scope in ("direct", "all") and m.round_id < last,
                review_opportunity=bool(answers and answers[0].round_id < last),
                status=thread.status if thread else None, resolution=thread.resolution if thread else None,
                repeated_from=asdict(repeated) if repeated != ref else None,
                clarifies=asdict(thread.clarifies) if thread and thread.clarifies else None,
                responses=[asdict(r) for r in responses],
                reviews=[asdict(r) for r in thread.reviews] if thread else [],
            ))
        if m.kind == MessageKind.RESPONSE:
            focus = ArgumentRef(m.target_message_id, m.target_refs[0])
            first = seen_links.setdefault((m.sender_id, focus), m.id)
            replies.append(dict(message_id=m.id, sender_id=m.sender_id, round_id=m.round_id,
                                act=m.act, target=asdict(focus), repeated_from=first if first != m.id else None,
                                mode="dialogue" if m.argument.dialogue_only else "corpus"))
    return dict(id=access.debate_id, committed_rounds=last, questions=questions, replies=replies,
                disagreements=[asdict(d) for d in state.disagreements])


def _coverage(questions):
    eligible = [q for q in questions if q["opportunity"]]
    responded = sum(bool(q["responses"]) for q in eligible)
    answered = sum(q["status"] == QuestionStatus.ANSWERED for q in eligible)
    return dict(questions=len(questions), last_round=sum(q["last_round"] for q in questions),
                opportunities=len(eligible), responded=responded, answered=answered,
                unanswered=len(eligible) - responded, responded_only=responded - answered,
                response_rate=ratio(responded, len(eligible)), answer_rate=ratio(answered, len(eligible)))


def summarize(histories):
    """Pool counts within one set. Repeated prefixes are separate observations."""
    questions = [q for h in histories for q in h["questions"]]
    replies = [r for h in histories for r in h["replies"]]
    disputes = [d for h in histories for d in h["disagreements"]]
    reviewable = [q for q in questions if q["review_opportunity"]]
    reviewed = sum(bool(q["reviews"]) for q in reviewable)
    resolved = sum(q["resolution"] == Resolution.RESOLVED for q in reviewable)
    disputed = sum(q["resolution"] == Resolution.DISPUTED for q in reviewable)
    reviews = Counter(r["act"] for q in reviewable for r in q["reviews"])
    accepted = [q for q in reviewable if any(r["act"] == DialogueAct.ACCEPT_ANSWER for r in q["reviews"])]
    return dict(
        histories=len(histories), committed_rounds=sum(h["committed_rounds"] for h in histories),
        coverage=_coverage(questions),
        by_audience={scope: _coverage([q for q in questions if q["scope"] == scope])
                     for scope in ("direct", "all", "user", "unaddressed")},
        review=dict(opportunities=len(reviewable), reviewed=reviewed, events=dict(reviews),
                    ever_accepted=len(accepted), disputed_after_acceptance=sum(
                        q["resolution"] == Resolution.DISPUTED for q in accepted),
                    resolved=resolved, disputed=disputed, open=len(reviewable) - resolved - disputed,
                    review_rate=ratio(reviewed, len(reviewable)), acceptance_rate=ratio(len(accepted), len(reviewable)),
                    resolution_rate=ratio(resolved, len(reviewable))),
        active_disagreements=len(disputes), persistent_disagreements=sum(d["persistent"] for d in disputes),
        repeated_questions=sum(q["repeated_from"] is not None for q in questions),
        repeated_links=sum(r["repeated_from"] is not None for r in replies),
        replies=len(replies), by_act=dict(Counter(r["act"] for r in replies)),
        by_mode=dict(Counter(r["mode"] for r in replies)),
    )
