"""Keep speaker-local diagnostics separate from material suitable for a blind judge."""

from dataclasses import asdict

from symposion.domain.response_graph import DialogueMove
from symposion.mas.deliberation.acts import validate_dialogue_act
from symposion.mas.deliberation.targets import target_candidates
from symposion.mas.memory.discussion import discussion_state

from ..shared.costs import check_metrics
from .transcript import DECISION_STAGES


def public_history(access, speaker):
    """Project public fields only, retaining message-local node and inference IDs."""
    return [dict(id=m.id, round_id=m.round_id, sender_id=m.sender_id, act=m.act,
                 target_message_id=m.target_message_id, target_refs=m.target_refs,
                 argument=asdict(m.argument), endorsed_refs=m.endorsed_refs)
            for m in access.visible_publications(speaker)]


def _stages(result, eligible):
    metrics = result["metrics"]
    stages = {}
    for name in DECISION_STAGES:
        meter = metrics.get(name)
        if meter is None:
            break
        check_metrics(meter)
        if (meter["agent_id"] != result["agent_id"] or meter["stage"] != name
                or meter["model"] != metrics["model"] or type(meter["valid"]) is not bool):
            raise ValueError("Decision usage differs from the recorded speaker or stage")
        stages[name] = dict(valid=meter["valid"], calls=meter["llm_calls"])
        if not meter["valid"]:
            break
    if (set(stages) != metrics.keys() & set(DECISION_STAGES)
            or metrics.get("target_selection", {}).get("candidate_count", 0) != len(eligible)):
        raise ValueError("Unexpected decision sequence or candidate count")
    for name, field in zip(DECISION_STAGES[1:], ("reading", "revision", "decision"), strict=True):
        if stages.get(name, {}).get("valid", False) != (result[field] is not None):
            raise ValueError("Saved decision does not match its stage")
    if result["decision"] is None and (result["answer"] is not None or metrics["first_pass_valid"] is not None):
        raise ValueError("Answer without a complete decision")
    return stages


def private_trace(key, row, before, move, diagnostic):
    """Check incomplete turns too. An eligible message alone does not prove a selection."""
    access, ctx, reading, decision, revision = move
    result = row["result"]
    speaker = result["agent_id"]
    eligible = [t.message_id for t in target_candidates(access, speaker)]
    stages = _stages(result, eligible)
    focus = None
    if reading:
        if (reading.message_id not in eligible
                or diagnostic["policy"] == "A" and reading.message_id != row["inbox_ids"][-1]
                or not all(isinstance(v, str) for v in asdict(reading).values())
                or not reading.thesis.strip() or not reading.reason.strip()):
            raise ValueError("Invalid recorded peer reading or target")
        focus = dict(message_id=reading.message_id, ref_id=reading.focus_ref)
    if revision:
        revision.check_reading(reading)
    if decision:
        if not all(isinstance(v, str) and v.strip() for v in (decision.reason, decision.goal)):
            raise ValueError("Missing act reason or goal")
        original = discussion_state(access, speaker).original_question(ctx.target, speaker)
        validate_dialogue_act(decision.act, ctx.target.argument, reading.focus_ref,
                              revision=revision, can_accept=original is not None)
        if row["message"] and row["message"]["act"] != decision.act:
            raise ValueError("Message differs from the chosen act")
    status = "committed" if diagnostic["committed"] else "withheld"
    if diagnostic["failure_stage"]:
        status = "failed"
    return dict(id=key, question=row["question"], **diagnostic, status=status, stages=stages,
                inbox_ids=row["inbox_ids"], eligible_target_ids=eligible, focus=focus,
                history=public_history(access, speaker), beliefs_before=before,
                reading=asdict(reading) if reading else None,
                revision={k: v for k, v in result["revision"].items() if k != "before"} if revision else None,
                decision=asdict(decision) if decision else None,
                answer=result["answer"], beliefs_after=row["beliefs_after"])


def _content(graph):
    """Present short replies in the same form even if only one arm requires a thesis."""
    if graph.dialogue_only:
        if isinstance(graph, DialogueMove):
            point, warrant = graph.point, graph.reason
        else:
            point, warrant = graph.nodes[1].text, graph.inferences[0].warrant
        return dict(point=point, response=graph.main_point.text, justification=warrant,
                    questions=[asdict(q) for q in graph.questions])
    return dict(nodes=[asdict(n) for n in graph.nodes], inferences=[asdict(i) for i in graph.inferences])


def blind_response(sample_id, question, task, access, corpus, action, statement):
    """Only accept the verified public wording of a change, never a private proposal."""
    speaker = task["speaker"]
    return dict(id=sample_id, question=question, speaker=speaker, history=public_history(access, speaker),
                target=dict(message_id=task["target"], ref_id=task["focus"]), act=task["act"],
                passages={key: corpus.read(key).text for key in task["passages"]},
                response=_content(action.argument), public_statement=statement)
