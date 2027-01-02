"""Hold history fixed while intervening on the target or response policy."""

from collections import Counter
from dataclasses import asdict, replace
from http.client import HTTPException

from symposion.agent.dialogue import execute_turn
from symposion.agent.tools import tools_for
from symposion.agent.turn_request import DEBATE_INTENT
from symposion.instrumentation import Meter
from symposion.knowledge.corpus import Corpus
from symposion.mas.communication.context import AgentContext
from symposion.mas.config import PROFILES
from symposion.mas.deliberation.acts import (
    INSTRUCTIONS, ActDecision, DialogueAct, dialogue_only, select_act, validate_dialogue_act,
)
from symposion.mas.deliberation.beliefs import Operation, Revision, initialize
from symposion.mas.deliberation.targets import select_target, target_candidates
from symposion.mas.deliberation.understanding import PeerReading, read_peer
from symposion.mas.failure_reason import public_failure_reason
from symposion.mas.memory.discussion import discussion_state
from symposion.mas.runner import corpus_path

from ..shared.costs import totals
from ..shared.digest import json_digest
from .dataset import access_from_input
from .matched import public_turn


def _context(row, access, target_id):
    reader = row["reader"]
    inbox = access.inbox(reader)
    return AgentContext(row["question"], reader, access.next_round, "response", inbox,
                        target_message_id=target_id, question_peer_id=inbox[-1].sender_id)


def _retain(access, reading):
    """Synthetic histories have no private decisions. Hold the opening thesis unchanged."""
    own = next(m for m in access.completed if m.sender_id == reading.reader_id and m.round_id == 1)
    beliefs = initialize(own)
    return Revision(beliefs, beliefs[0].id, Operation.RETAIN, "", "Keep the opening position.",
                    reading.message_id, reading.focus_ref)


def _fixed_moves(row, label, access):
    """Intervene at the act boundary. No evaluation criterion enters the speaker request."""
    focus = label["focus"]
    ctx = _context(row, access, focus["message_id"])
    target = ctx.target
    graph = target.argument
    points = {n.id: n.text for n in graph.nodes} | {i.id: i.warrant for i in graph.inferences}
    reading = PeerReading(ctx.agent_id, target.sender_id, target.id, focus["ref_id"],
                          graph.thesis.text, points[focus["ref_id"]], "", "")
    reading.check(ctx.agent_id, target)
    revision = _retain(access, reading)
    original = discussion_state(access, ctx.agent_id).original_question(target, ctx.agent_id)
    acts = [DialogueAct(label["preferred_acts"][0])]
    if label["scenario"] == "ambiguous_question":
        acts.append(DialogueAct.DEFER)
    for act in acts:
        validate_dialogue_act(act, graph, reading.focus_ref, revision=revision, can_accept=original is not None)
        decision = ActDecision(act, "Address the selected point under its stated conditions.", INSTRUCTIONS[act])
        yield ctx, reading, decision, revision


def preview(inputs, labels):
    """Bind the interventions before any model call without choosing targets for the model."""
    decisions = []
    maximum = 0
    for row, label in zip(inputs, labels, strict=True):
        access = access_from_input(row)
        if label["score_scope"] == "message":
            maximum += len(target_candidates(access, row["reader"]))
            continue
        for ctx, reading, decision, revision in _fixed_moves(row, label, access):
            decisions.append(dict(id=row["id"], act=decision.act, focus=label["focus"],
                                  paired=dialogue_only(decision.act, revision),
                                  digest=json_digest([row, asdict(reading), asdict(decision), asdict(revision)])))
    pairs = sum(d["paired"] for d in decisions)
    return dict(decisions=decisions, paired_acts=pairs, fixed_replies=len(decisions) + pairs,
                max_target_replies=maximum)


def _answer(meter, access, ctx, reading, decision, revision, aware, corpus, corrections, *,
            tagged=False, relaxed=False, separate_revision=False, correction_metrics=None):
    own = tuple(public_turn(ctx.question, m) for m in access.completed if m.sender_id == ctx.agent_id)
    if decision.act == DialogueAct.ACCEPT_ANSWER:
        original = discussion_state(access, ctx.agent_id).original_question(ctx.target, ctx.agent_id)
        if original is None:
            raise ValueError("No original question for acceptance")
        ctx = replace(ctx, accepted_question=original.text)
    compact = aware and dialogue_only(decision.act, revision)
    evidence = () if compact else next(t.answer.citations for t in reversed(own) if t.answer.citations)
    ctx = replace(ctx, act_responses=aware, fixed_passage_ids=evidence, relaxed_graph=relaxed,
                  separate_revision=separate_revision)
    profile = PROFILES[ctx.agent_id]
    result = execute_turn(ctx.question, corpus, meter, own, agentic=True, profile=profile,
                          registry=tools_for(profile, structured=True), task_intent=DEBATE_INTENT,
                          agent_context=ctx, reading=reading, decision=decision, revision=revision,
                          on_correction=corrections.append, correction_metrics=correction_metrics, tagged=tagged)
    answer = result.answer
    if (answer.target_refs != (reading.focus_ref,) or answer.argument.dialogue_only != compact
            or not set(answer.citations) <= set(evidence)):
        raise ValueError("Generated reply escaped the frozen intervention")
    return asdict(answer)


def _attempt(client, reader, stage, generate):
    meter = Meter(client, agent_id=reader, stage=stage)
    corrections = []
    try:
        result = generate(meter, corrections)
        error = None
    except (ValueError, RuntimeError, OSError, HTTPException) as exc:
        result, error = None, public_failure_reason(f"{type(exc).__name__}: {exc}")
    return dict(result=result, error=error, metrics=meter.report(), corrections=len(corrections))


def _fixed(row, label, client, journal, corpus):
    access = access_from_input(row)
    outputs = []
    for ctx, reading, decision, revision in _fixed_moves(row, label, access):
        key = f'{row["id"]}-{decision.act.value}'
        frozen = json_digest([row, asdict(reading), asdict(decision), asdict(revision)])
        modes = [False, True] if dialogue_only(decision.act, revision) else [False]
        if len(modes) == 2 and decision.act in (DialogueAct.DEFER, DialogueAct.REQUEST_EVIDENCE):
            modes.reverse()
        for aware in modes:
            mode = "dialogue" if aware else "cited"
            trial_id = f"{key}-{mode}"

            def generate(meter, corrections):
                return _answer(meter, access, ctx, reading, decision, revision, aware, corpus, corrections)

            record = journal.get(trial_id, lambda: _attempt(client, ctx.agent_id, "fixed_act", generate))
            outputs.append(dict(trial_id=trial_id, id=row["id"], pair=key, mode=mode, decision_digest=frozen,
                                act=decision.act, focus=label["focus"], **record))
    return outputs


def _respond(meter, access, ctx, corpus, corrections):
    """Generate one common cited continuation per target, independent of who selected it."""
    reader, target = ctx.agent_id, ctx.target
    reading = read_peer(meter, reader, ctx.question, target)
    state = discussion_state(access, reader)
    progress = (state.question_progress(target.id, reading.focus_ref)
                if reading.focuses_question(target) else None)
    previous = next(m.argument for m in reversed(access.completed) if m.sender_id == reader)
    revision = _retain(access, reading)
    decision = select_act(meter, PROFILES[reader], ctx.question, reading, target, previous,
                          revision=revision, answered_question=state.original_question(target, reader),
                          question_progress=progress)
    answer = _answer(meter, access, ctx, reading, decision, revision, False, corpus, corrections)
    return dict(answer=answer, act=decision.act, focus_ref=reading.focus_ref)


def _targets(row, label, orders, client, journal, corpus):
    access = access_from_input(row)
    reader = row["reader"]
    options = [c.message_id for c in target_candidates(access, reader)]
    previous, reference = options[-1], label["focus"]["message_id"]
    if previous != label["previous"] or reference not in options:
        raise ValueError("Inconsistent target control")
    choices = []
    for trial in orders:
        def generate(meter, corrections):
            choice = select_target(meter, PROFILES[reader], row["question"], access,
                                   reverse_candidates=trial["order"] == "reversed")
            return choice.resolve(access, reader).id

        selection = journal.get(trial["trial_id"], lambda: _attempt(client, reader, "selection", generate))
        choices.append(dict(**trial, previous=previous, reference=reference, **selection))
    selected = {c["result"] for c in choices if not c["error"]}
    replies = []
    for target_id in options:
        if target_id not in selected | {reference, previous}:
            continue
        ctx = _context(row, access, target_id)
        key = f'{row["id"]}-{target_id}'

        def generate(meter, corrections):
            return _respond(meter, access, ctx, corpus, corrections)

        response = journal.get(key, lambda: _attempt(client, reader, "target_response", generate))
        replies.append(dict(trial_id=key, id=row["id"], target_message_id=target_id, **response))
    return choices, replies


def run_controls(plan, inputs, labels, client, journal, pool):
    corpora = {a: Corpus(corpus_path(a, False)) for a in plan["agents"]}
    cases = list(zip(inputs, labels, strict=True))

    def process(case):
        row, label = case
        corpus = corpora[row["reader"]]
        if label["score_scope"] == "focus":
            return [], [], _fixed(row, label, client, journal, corpus)
        orders = [t for t in plan["target_presentations"] if t["id"] == row["id"]]
        return (*_targets(row, label, orders, client, journal, corpus), [])

    blocks = list(pool.map(process, cases))
    choices, replies, fixed = [[row for batch in group for row in batch] for group in zip(*blocks)]
    pairs = Counter(r["pair"] for r in fixed if not r["error"])
    ordered_pairs = [selection for selection, _, _ in blocks
                     if len(selection) == 2 and not any(c["error"] for c in selection)]
    summary = dict(selections=len(choices), selection_errors=sum(bool(c["error"]) for c in choices),
                   selected_reference=sum(c["result"] == c["reference"] for c in choices),
                   previous_reference=sum(c["previous"] == c["reference"] for c in choices),
                   complete_order_pairs=len(ordered_pairs),
                   order_disagreements=[a["id"] for a, b in ordered_pairs if a["result"] != b["result"]],
                   target_replies=len(replies), target_errors=sum(bool(r["error"]) for r in replies),
                   fixed_replies=len(fixed), fixed_errors=sum(bool(r["error"]) for r in fixed),
                   complete_act_pairs=sum(n == 2 for n in pairs.values()),
                   usage=totals([r["metrics"] for r in choices + replies + fixed]))
    return summary, dict(selections=choices, target_replies=replies, act_replies=fixed)
