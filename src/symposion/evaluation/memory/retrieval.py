"""Evaluate debate memory ranking and the evidence that reaches the answer request offline."""

import json
from collections import Counter
from dataclasses import asdict, replace
from pathlib import Path
from statistics import mean

from symposion.agent.state import State
from symposion.agent.tools import ToolRegistry, tools_for
from symposion.agent.turn_request import DEBATE_INTENT, build_request
from symposion.mas.config import PROFILES
from symposion.mas.memory.belief_versions import BeliefVersion
from symposion.mas.memory.context_budget import (
    AnswerView, ContextBudget, budget_from_config, pack_memory,
)
from symposion.mas.memory.ranking import select_memories
from symposion.mas.memory.retrieval import build_scope

from ..shared.metrics import score
from ..shared.reports import write_json
from .dataset import DATASET, DECISION, Probe, load_pilot


def _extract(probe):
    access = replace(probe.access, next_round=1, completed=())
    private = shared = ()
    for batch in probe.batches:
        access = replace(access, next_round=access.next_round + 1,
                         completed=access.completed + batch.messages)
        updates, common = batch.memory_updates(access, private)
        private += updates
        shared += common
    return private, shared


def _payload(probe, scope, budget):
    """Inspect the real serialized first step, without invoking a provider."""
    ctx = probe.context
    memory = pack_memory(scope, budget, probe.revision)
    view = AnswerView(ctx, budget, probe.reading, probe.revision, memory)
    profile = PROFILES[ctx.agent_id]
    registry = ToolRegistry(s for s in tools_for(profile, structured=True) if s.corpus_tool)
    request = build_request(
        State(ctx.question, task_intent=DEBATE_INTENT), "fixture", probe.history,
        profile=profile, registry=registry, agentic=True, agent_context=replace(ctx, answer_view=view),
        reading=probe.reading, decision=DECISION, revision=probe.revision)
    return json.loads(request["messages"][-1]["content"])


def _check_beliefs(probe, scope, selection, payload):
    def source(b):
        return f"{b.source_message}/{b.source_ref}"

    expected = [probe.current] if probe.current else []
    scoped = [source(r.belief) for r in scope.private if isinstance(r, BeliefVersion)]
    selected = [source(r.belief) for r in selection.active_beliefs]
    before = payload.get("belief_revision", {}).get("before", [])
    requested = [f"{b['source_message']}/{b['source_ref']}" for b in before if b["active"]]
    requested.extend(f"{s['message_id']}/{s['ref_id']}"
                     for item in payload.get("debate_memory", []) if item.get("kind") == "belief"
                     for s in item["sources"])
    states = dict(scope=scoped, selected=selected, request=requested)
    stale = {ref for refs in states.values() for ref in refs if ref not in expected}
    valid = all(refs == expected for refs in states.values()) and before == [
        asdict(b) for b in probe.revision.before]
    return dict(expected=probe.current, **states, stale_as_current=sorted(stale), valid=valid)


def _check_items(probe, items, eligible, errors):
    """Identify a packed record only when its entire attributed content survived."""
    ids = []
    for index, item in enumerate(items):
        key = next((k for k, value in probe.evidence.items() if value == item), None)
        if key is None:
            errors.append(f"attribution:{index}")
        elif key not in eligible or key in ids:
            errors.append(f"unexpected:{key}")
            key = None
        ids.append(key)
    return ids


def _miss_reason(key, extracted, visible, eligible, ranked, expected):
    if key not in extracted:
        return "extraction"
    if key not in visible:
        return "visibility"
    if key not in eligible:
        return "selection"
    if key in expected:
        return "packing"
    return "cutoff" if key not in ranked else "budget"


def _measure(ids, gold, required, k):
    if not gold:
        return None
    metrics = score(ids, dict.fromkeys(gold, 1), k)
    return dict(precision=metrics["precision"], recall=metrics["recall"], rr=metrics["rr"],
                required_complete=required <= set(ids) if required else None)


def _expected_pack(probe, eligible, budget):
    # An independent size check separates a budget miss from a lost or malformed item.
    accepted = []
    for key in eligible:
        items = [probe.evidence[k] for k in [*accepted, key]]
        if len(json.dumps(items, ensure_ascii=False)) <= budget.max_memory_chars:
            accepted.append(key)
            if len(accepted) == budget.top_k:
                break
    return accepted


def assess(probe: Probe, budget: ContextBudget):
    actor = probe.context.agent_id
    private, shared = _extract(probe)
    scope = build_scope(probe.access, probe.context, private, shared, reading=probe.reading)
    selection = select_memories(scope, top_k=None)
    payload = _payload(probe, scope, budget)
    items = payload.get("debate_memory", [])
    beliefs = _check_beliefs(probe, scope, selection, payload)

    extracted = {r.memory_id for r in private + shared}
    visible = {r.memory_id for r in scope.private + scope.shared}
    forbidden = {k for k, v in probe.evidence.items() if v.get("reader", actor) != actor}
    forbidden.update(r.memory_id for r in private if r.ownership.owner_id != actor)
    boundary = probe.context.round_id - budget.window_size
    recent = {k for k, v in probe.evidence.items() if v["sources"][0]["round_id"] >= boundary}
    labels = set(probe.required + probe.relevant)
    gold = labels - recent
    required = set(probe.required) - recent
    control = None if gold else ("recent_only" if labels else "no_hit")

    errors = []
    ordered = [hit.record.memory_id for hit in selection.history]
    forbidden_hits = (visible | set(ordered) | {r.memory_id for r in selection.active_beliefs}) & forbidden
    if any(item.get("reader", actor) != actor for item in items):
        forbidden_hits.add("request:foreign_reader")
    if forbidden_hits:
        errors.append("forbidden")
    if not beliefs["valid"]:
        errors.append("belief")
    eligible = []
    for key in ordered:
        if key not in probe.evidence or key in eligible:
            errors.append(f"invalid_candidate:{key}")
        elif key not in recent and key not in forbidden:
            eligible.append(key)
    ranked = eligible[:budget.top_k]
    expected = _expected_pack(probe, eligible, budget)
    packed = _check_items(probe, items, eligible, errors)
    if packed != expected:
        errors.append("packing")
    misses = {key: _miss_reason(key, extracted, visible, eligible, ranked, expected)
              for key in sorted(gold - set(packed))}

    return dict(
        id=probe.id, category=probe.category, debate=probe.access.debate_id,
        speaker=actor, round_id=scope.round_id, focus=asdict(scope.query.focus), why=probe.why,
        control=control, required=sorted(required), relevant=sorted(gold - required),
        already_visible=sorted(labels & recent), forbidden_hits=sorted(forbidden_hits),
        sources={key: probe.evidence[key]["sources"] for key in sorted(labels | set(eligible))},
        beliefs=beliefs, candidates=eligible, ranked=ranked, packed=packed,
        memory_chars=len(json.dumps(items, ensure_ascii=False)) if items else 0,
        budget_dropped=[k for k in ranked if k not in expected],
        backfilled=[k for k in packed if k and k not in ranked],
        metrics={name: _measure(ids, gold, required, budget.top_k)
                 for name, ids in (("ranked", ranked), ("packed", packed))},
        misses=misses, errors=errors)


def _summary(rows, stage):
    scored = [row["metrics"][stage] for row in rows if not row["control"]]
    required = [s["required_complete"] for s in scored if s["required_complete"] is not None]
    return dict(scored=len(scored), precision=mean(s["precision"] for s in scored) if scored else None,
                recall=mean(s["recall"] for s in scored) if scored else None,
                mrr=mean(s["rr"] for s in scored) if scored else None,
                required_probes=len(required), required_complete=sum(required))


def evaluate(probes, budget):
    rows = [assess(probe, budget) for probe in probes]
    controls = {}
    for kind in ("no_hit", "recent_only"):
        subset = [row for row in rows if row["control"] == kind]
        controls[kind] = dict(probes=len(subset),
                              ranked_hits=sum(bool(r["ranked"]) for r in subset),
                              packed_hits=sum(bool(r["packed"]) for r in subset))
    report = dict(
        dataset=DATASET, probes=len(rows), budget=asdict(budget),
        ranked=_summary(rows, "ranked"), packed=_summary(rows, "packed"), controls=controls,
        belief_checks_passed=sum(r["beliefs"]["valid"] for r in rows),
        stale_as_current=sum(bool(r["beliefs"]["stale_as_current"]) for r in rows),
        forbidden_hits=sum(bool(r["forbidden_hits"]) for r in rows),
        attribution_errors=sum(e.startswith("attribution:") for r in rows for e in r["errors"]),
        budget_dropped=sum(len(r["budget_dropped"]) for r in rows),
        backfilled=sum(len(r["backfilled"]) for r in rows),
        misses_by_stage=dict(Counter(v for r in rows for v in r["misses"].values())),
        integrity_failures=[r["id"] for r in rows if r["errors"]])
    return report, rows


def configure(parser):
    parser.add_argument("--top-k", type=int, help="History slots per request (default 3)")
    parser.add_argument("--window-size", type=int, help="Recent complete rounds (default 1)")
    parser.add_argument("--max-memory-chars", type=int, help="Serialized recall budget (default 2048)")
    parser.add_argument("--probes", nargs="+", help="Subset of pilot IDs, e.g. D09 D10")
    parser.add_argument("--output", type=Path, help="New directory for summary and per-probe reports")
    parser.set_defaults(handler=main, parser=parser)


def main(args):
    try:
        budget = budget_from_config(dict(memory="recall", memory_top_k=args.top_k,
                                         window_size=args.window_size,
                                         max_memory_chars=args.max_memory_chars))
        probes = load_pilot()
        if args.probes:
            probes = [p for p in probes if p.id in args.probes]
            if len(probes) != len(args.probes):
                raise ValueError("Expected distinct, known debate memory probe IDs")
        report, rows = evaluate(probes, budget)
        if args.output:
            args.output.mkdir(parents=True, exist_ok=False)
            write_json(args.output / "summary.json", report)
            (args.output / "per_probe.jsonl").write_text(
                "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
        print(json.dumps(report, indent=2))
        if report["integrity_failures"]:
            raise SystemExit(1)
    except (OSError, LookupError, ValueError) as exc:
        args.parser.error(str(exc))
