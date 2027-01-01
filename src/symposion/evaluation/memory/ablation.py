"""Compare full, window and recall answers on the same frozen debate prefixes."""

import json
import sys
from collections import Counter
from contextlib import redirect_stdout
from dataclasses import asdict
from http.client import HTTPException
from pathlib import Path
from time import monotonic

from symposion.agent.dialogue import execute_turn
from symposion.agent.state import Observation, State
from symposion.agent.tools import ToolRegistry, tools_for
from symposion.agent.turn_request import DEBATE_INTENT, build_request
from symposion.instrumentation import Meter
from symposion.mas.communication.response import (
    FULL_HISTORY_NOTE, MEMORY_GUIDANCE, PARTIAL_HISTORY_NOTE, TARGET_HISTORY_NOTE,
)
from symposion.mas.config import PROFILES
from symposion.mas.memory.context_budget import budget_from_config
from symposion.models.client import ModelClient, add_model_options

from ..shared.digest import json_digest
from ..shared.reports import usage, write_json
from . import GROUPS
from .prefix import Prefix, freeze


def _options(case, group):
    profile = PROFILES[case.context.agent_id]
    registry = ToolRegistry([tools_for(profile, structured=True).named("answer")])
    return dict(profile=profile, registry=registry, agentic=True, agent_context=case.view(group),
                reading=case.reading, decision=case.decision, revision=case.revision)


def _request(case, group, client):
    observations = tuple(Observation(p.id, p.text) for p in case.evidence)
    state = State(case.context.question, task_intent=DEBATE_INTENT, observations=observations)
    request = build_request(state, client.model, case.history, **_options(case, group))
    return client.prepare(request)


def _audit(case: Prefix, client):
    """Check the model-facing inputs, including both sides of the recent history."""
    variants = {}
    fixed = dict(peer_reading=asdict(case.reading), dialogue_decision=asdict(case.decision),
                 belief_revision=asdict(case.revision) if case.revision else None,
                 observations=[dict(passage_id=p.id, text=p.text) for p in case.evidence])
    fixed = json.loads(json.dumps(fixed))
    for group in GROUPS:
        request = _request(case, group, client)
        system, *history, final = request["messages"]
        context = json.loads(final["content"])
        inbox = context.pop("inbox")
        memory = context.pop("debate_memory", [])
        expected = json.loads(case.memory_json) if group == "recall" and case.memory_json else []
        tools = [tool["function"]["name"] for tool in request["tools"]]
        if (tools != ["answer"] or context["target_message_id"] != case.reading.message_id
                or any(context.get(k) != v for k, v in fixed.items())
                or context["citable_passage_ids"] != sorted(case.context.fixed_passage_ids)
                or context["steps_left"] != 1 or memory != expected):
            raise ValueError("Unexpected answer tools, target, decisions, evidence or memory")
        # Only the partial-history notice and guidance for injected items vary.
        prompt = system["content"].replace(MEMORY_GUIDANCE, "")
        prompt = prompt.replace(PARTIAL_HISTORY_NOTE, FULL_HISTORY_NOTE).replace(TARGET_HISTORY_NOTE, FULL_HISTORY_NOTE)
        controls = dict(request, messages=[prompt, context])
        if group == "full":
            reference, own, peer = controls, history, inbox
            if (len(own) != 2 * len(case.history)
                    or any(json.loads(m["content"]) != json.loads(json.dumps(asdict(t.answer)))
                           for m, t in zip(own[1::2], case.history))
                    or [m["id"] for m in peer] != [m.id for m in case.context.peers]):
                raise ValueError("Incomplete full-history control")
        elif (controls != reference or history != own[-2 * case.budget.window_size:]
              or inbox != [m for m in peer if m["round_id"] >= case.context.round_id - case.budget.window_size
                           or m["id"] == case.reading.message_id]):
            raise ValueError("Conditions differ outside the allowed memory projection")
        variants[group] = dict(request_sha256=json_digest(request), history_turns=len(history) // 2,
                               inbox_ids=[m["id"] for m in inbox], memory_items=len(memory),
                               memory_chars=len(case.memory_json) if memory else 0)
    return variants


def _schedule(blocks, repeat):
    schedule = []
    for iteration in range(1, repeat + 1):
        for block in blocks:
            offset = (len(schedule) // len(GROUPS)) % len(GROUPS)
            for group in GROUPS[offset:] + GROUPS[:offset]:
                schedule.append(dict(block=block, iteration=iteration, group=group,
                                     file=f"{block}-{iteration}-{group}.json"))
    return schedule


def _policy(blocks):
    if any(b["prefix"]["context"].get("act_responses") for b in blocks.values()):
        return "act-or-last-cited-turn-v2"
    return "previous-speaker-citations-v1"


def manifest(cases, client, repeat):
    """Persist speaker-local inputs and request fingerprints. Never serialize a client."""
    if repeat < 1 or not cases:
        raise ValueError("Expected a positive repeat count and at least one prefix")
    blocks = {f"P{i:02d}": dict(prefix=case.snapshot(), variants=_audit(case, client))
              for i, case in enumerate(cases, 1)}
    data = dict(policy=_policy(blocks), provider=client.provider, model=client.model,
                blocks=blocks, schedule=_schedule(blocks, repeat))
    return dict(data, sha256=json_digest(data))


class _AnswerMeter(Meter):
    """Verify the frozen request before sending it. Corrections keep the same data."""

    def __init__(self, client, actor, expected):
        super().__init__(client, agent_id=actor, stage="answer")
        self.expected = expected
        self.context = None

    def complete(self, request):
        prepared = self.prepare(request)
        if self.context is None:
            if json_digest(prepared) != self.expected:
                raise ValueError("Generation request differs from the frozen preview")
            self.context = prepared["messages"][1:]
        elif prepared["messages"][1:] != self.context:
            raise ValueError("Correction changed the answer context")
        return super().complete(request)


def _generate(case, group, client, fingerprint):
    meter = _AnswerMeter(client, case.context.agent_id, fingerprint)
    corrections = []
    start = monotonic()
    answer = error = None
    try:
        with redirect_stdout(sys.stderr):
            turn = execute_turn(case.context.question, {p.id: p.text for p in case.evidence},
                                meter, case.history, task_intent=DEBATE_INTENT,
                                on_correction=corrections.append, **_options(case, group))
        answer = asdict(turn.answer)
    except (ValueError, RuntimeError, OSError, HTTPException) as exc:
        error = f"{type(exc).__name__}: {exc}"
    metrics = dict(meter.report(), turn_ms=round((monotonic() - start) * 1000, 2),
                   correction_count=len(corrections), correction_reasons=corrections)
    return dict(answer=answer, error=error, metrics=metrics)


def _report(data, rows, live):
    blocks = data["blocks"]
    comparisons = []
    for key, block in blocks.items():
        prefix, variants = block["prefix"], block["variants"]
        ctx = prefix["context"]
        comparisons.append(dict(block=key, source=prefix["source"], round_id=ctx["round_id"],
                                agent_id=ctx["agent_id"], target=prefix["reading"]["message_id"],
                                focus=prefix["reading"]["focus_ref"], evidence=ctx["fixed_passage_ids"],
                                full_turns=variants["full"]["history_turns"],
                                window_turns=variants["window"]["history_turns"],
                                memory_items=variants["recall"]["memory_items"],
                                memory_chars=variants["recall"]["memory_chars"]))
    report = dict(live=live, provider=data["provider"], model=data["model"],
                  planned=len(data["schedule"]), prefixes=len(blocks),
                  recall_changed=sum(bool(c["memory_items"]) for c in comparisons),
                  comparisons=comparisons)
    if live:
        groups = {}
        for group in GROUPS:
            subset = [r for r in rows if r["group"] == group]
            groups[group] = dict(trials=len(subset), answered=sum(r["answer"] is not None for r in subset),
                                 corrections=sum(r["metrics"]["correction_count"] for r in subset),
                                 **usage([r["metrics"] for r in subset]))
        pairs = Counter((r["block"], r["iteration"]) for r in rows if r["answer"] is not None)
        report.update(groups=groups, complete_triplets=sum(n == len(GROUPS) for n in pairs.values()),
                      failures=[r["file"] for r in rows if r["error"]])
    return report


def _saved_trials(output, data):
    """Validate the whole saved run before paying for any missing trials."""
    saved = json.loads((output / "manifest.json").read_text(encoding="utf-8"))
    expected = json.loads(json.dumps(data))
    if saved != expected:
        # Intermediate previews serialized an absent question addressee as null.
        # Reconstruct only that encoding and require its exact fingerprint too.
        for block in expected["blocks"].values():
            block["prefix"]["context"].setdefault("question_peer_id", None)
        del expected["sha256"]
        expected["sha256"] = json_digest(expected)
        if saved != expected:
            raise ValueError("Frozen prefix, evidence, schedule or model settings changed")
    cache = {}
    for trial in data["schedule"]:
        result = output / trial["file"]
        if not result.exists():
            continue
        row = json.loads(result.read_text(encoding="utf-8"))
        signature = row.pop("sha256")
        if (signature != json_digest(row) or row["manifest_sha256"] != saved["sha256"]
                or any(row[k] != v for k, v in trial.items())
                or (row["answer"] is None) == (row["error"] is None)):
            raise ValueError(f"Incompatible result in {result.name}")
        cache[result.name] = row
    return saved, cache


def load_run(directory):
    """Load a finished experiment without reopening transcripts or trusting file paths."""
    data = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    signature = data.pop("sha256")
    if data["policy"] != _policy(data["blocks"]) or signature != json_digest(data):
        raise ValueError("Invalid ablation manifest or evidence policy")
    data["sha256"] = signature
    blocks = [f"P{i+1:02d}" for i in range(len(data["blocks"]))]
    schedule = data["schedule"]
    if (not blocks or set(blocks) != data["blocks"].keys() or not schedule
            or schedule != _schedule(blocks, len(schedule) // (len(blocks) * len(GROUPS)))):
        raise ValueError("Invalid ablation schedule")
    _, rows = _saved_trials(directory, data)
    if len(rows) != len(schedule):
        raise ValueError("Incomplete generation. Resume the ablation before judging.")
    return data, rows


def run(cases, client, output, *, live=False, resume=False, repeat=1):
    if (live and not output) or (resume and not live):
        raise ValueError("Use --output for live runs and --live for resume")
    data = manifest(cases, client, repeat)
    cache = {}
    if resume:
        data, cache = _saved_trials(output, data)
    if output and not resume:
        output.mkdir(parents=True, exist_ok=False)
        write_json(output / "manifest.json", data)
    rows = []
    if live:
        by_block = dict(zip(data["blocks"], cases, strict=True))
        for trial in data["schedule"]:
            name = trial["file"]
            if name in cache:
                rows.append(cache[name])
                continue
            block, group = trial["block"], trial["group"]
            print(f"Generating {name}", file=sys.stderr)
            fingerprint = data["blocks"][block]["variants"][group]["request_sha256"]
            generated = _generate(by_block[block], group, client, fingerprint)
            row = dict(trial, manifest_sha256=data["sha256"], **generated)
            write_json(output / name, dict(row, sha256=json_digest(row)))
            rows.append(row)
    report = _report(data, rows, live)
    if output:
        write_json(output / "summary.json", report)
    return report


def configure(parser):
    add_model_options(parser)
    parser.add_argument("--transcript", type=Path, nargs="+", required=True)
    parser.add_argument("--round", type=int, default=3, help="Response round to replay (default 3)")
    parser.add_argument("--directory", type=Path, help="Parent directory of the speaker corpora")
    parser.add_argument("--window-size", type=int)
    parser.add_argument("--top-k", type=int)
    parser.add_argument("--max-memory-chars", type=int)
    parser.add_argument("--repeat", type=int, default=1)
    parser.add_argument("--output", type=Path, help="New private experiment directory")
    parser.add_argument("--live", action="store_true", help="Generate fresh answers with the selected provider")
    parser.add_argument("--resume", action="store_true", help="Use a matching preview or resume missing trials")
    parser.set_defaults(handler=main, parser=parser)


def main(args):
    try:
        budget = budget_from_config(dict(memory="recall", memory_top_k=args.top_k,
                                         window_size=args.window_size, max_memory_chars=args.max_memory_chars))
        if len({p.resolve() for p in args.transcript}) != len(args.transcript):
            raise ValueError("Duplicate transcript. Use --repeat for repetitions")
        cases = [case for path in args.transcript for case in freeze(path, args.round, budget, args.directory)]
        client = ModelClient.configure(args.provider, args.model, live=args.live)
        report = run(cases, client, args.output, live=args.live, resume=args.resume, repeat=args.repeat)
        print(json.dumps(report, indent=2, ensure_ascii=False))
        if report.get("failures"):
            raise SystemExit(1)
    except (OSError, ValueError, TypeError, LookupError, AttributeError) as exc:
        args.parser.error(str(exc))
