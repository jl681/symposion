"""Compare revision placement on fixed P1 tasks. Only the separate arm makes calls."""

import json
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout
from dataclasses import asdict, replace
from pathlib import Path

from symposion.agent.actions import StructuredAnswer
from symposion.agent.tools.answer import validate_inline_citations
from symposion.agent.tools.structured_answer import REVISION_HINT
from symposion.domain.argument import Argument, ArgumentNode
from symposion.domain.response_graph import CitedResponse, DialogueMove
from symposion.mas.communication.response import EMBEDDED_REVISION_GUIDANCE, SEPARATE_REVISION_GUIDANCE
from symposion.models.client import ModelClient

from ..shared.costs import check_metrics, ratio
from ..shared.digest import json_digest
from ..shared.reports import write_json
from . import drafts, graphs
from .ablation import Journal, _jsonl
from .archive import read_record

MODES = ("strict", "separate")


def _public_revision(move):
    """Only the previously proposed public sentence and its public provenance can leave the turn."""
    _, ctx, reading, _, revision = move
    reading.check(ctx.agent_id, ctx.target)
    revision.check_reading(reading)
    if not revision.statement:
        raise ValueError("Expected a public change of position")
    return dict(sender_id=ctx.agent_id, operation=revision.operation.value, statement=revision.statement,
                target_message_id=reading.message_id, focus_ref=reading.focus_ref)


def checked_answer(task, result, move, model):
    """Check a saved P1 or P1.5 attempt against its fixed inputs before using its answer."""
    usage = result["usage"]
    check_metrics(usage)
    valid, retry = result["valid"], result["retried"]
    if (task.keys() & result.keys() != {"context_digest"} or usage["stage"] != "fixed_graph"
            or usage["model"] != model or type(valid) is not bool or type(retry) is not bool
            or usage["llm_calls"] != 1 + retry
            or usage["agent_id"] != task["speaker"] or result["context_digest"] != task["context_digest"]
            or valid != (result["answer"] is not None) or valid != (result["final_error"] is None)
            or result["first_pass_valid"] is not (valid and not retry)
            or (result["first_error"] is None) != result["first_pass_valid"]):
        raise ValueError("Inconsistent fixed revision attempt")
    separate = task["mode"] == "separate"
    expected = _public_revision(move) if separate and valid else None
    if result.get("public_revision") != expected:
        raise ValueError("Public statement differs from the proposed revision or its author and focus")
    if not valid:
        return
    _, ctx, reading, decision, revision = move
    data = result["answer"]
    raw = data["argument"]
    relaxed = task["mode"] == "relaxed"
    if relaxed and task["evidence"] == "none":
        nodes = tuple(ArgumentNode.from_dict(n) for n in raw["nodes"])
        graph = DialogueMove(**dict(raw, nodes=nodes))
    elif relaxed:
        graph = CitedResponse(**raw)
    else:
        graph = Argument.from_dict(raw)
    action = StructuredAnswer(**dict(data, argument=graph))
    if json_digest(asdict(action)) != json_digest(data):
        raise ValueError("Recorded answer differs from its scheduled representation")
    graph.validate_citations(task["passages"])
    validate_inline_citations(graph.render(), action.citations)
    if graph.dialogue_only != (task["evidence"] == "none") or "$revision" in graph.render():
        raise ValueError("Expected the scheduled response format without placeholders")
    ctx = replace(ctx, act_responses=True, fixed_passage_ids=task["passages"],
                  relaxed_graph=relaxed, separate_revision=separate)
    ctx.response_policy().validate(action, reading, revision, decision)
    return action


def _separate_task(control, move, corpus, model):
    """The only tool schema change is removal of the embedded revision hint."""
    request = graphs._preview(move, corpus, model, "separate")
    if graphs._context_digest(request) != control["context_digest"]:
        raise ValueError("Revision placement changed the frozen speaker context")
    digest = json_digest(request)
    # Reverse only the two intended edits, then compare the entire request with P1.
    system = request["messages"][0]
    if system["content"].count(SEPARATE_REVISION_GUIDANCE) != 1:
        raise ValueError("Missing separate revision instructions")
    system["content"] = system["content"].replace(SEPARATE_REVISION_GUIDANCE, EMBEDDED_REVISION_GUIDANCE)
    fields = request["tools"][0]["function"]["parameters"]["properties"]
    claim, = (item["properties"] for item in fields["draft"]["items"]["anyOf"] if "endorse" in item["properties"])
    claim["text"]["description"] += REVISION_HINT
    if json_digest(request) != control["request_digest"]:
        raise ValueError("Revision placement changed the strict answer contract")
    return dict(control, mode="separate", request_digest=digest)


def _prepare(directory, run_dir, baseline):
    return prepare_comparison(*graphs.prepare(directory, run_dir), baseline)


def prepare_comparison(original, moves, corpora, baseline):
    """Bind the separate arm to the exact saved P1 controls and frozen requests."""
    saved = json.loads((baseline / "manifest.json").read_text(encoding="utf-8"))
    signature = json_digest(original)
    if json_digest(saved) != signature:
        raise ValueError("Expected the same P1 schedule, requests, archive, model and repair policy")
    controls, schedule = {}, []
    for task in original["schedule"]:
        key = task["pair"]
        move = moves[key]
        if task["mode"] != "strict" or not move[-1].statement:
            continue
        if task["evidence"] != "reconstructed" or not task["passages"] or key in controls:
            raise ValueError("Expected one cited P1 control per archived revision")
        result = read_record(baseline / "records" / f"{key}-strict.json", signature)
        checked_answer(task, result, move, original["model"])
        controls[key] = task | result
        corpus = corpora["archive"][task["speaker"]]
        schedule.append(_separate_task(task, move, corpus, original["model"]))
    if not schedule:
        raise ValueError("No P1 speaker tasks with a public revision")
    manifest = dict(experiment="dialogue_revisions_v1", baseline_digest=signature,
                    controls_digest=json_digest(controls), repair_policy=original["repair_policy"],
                    strict=original["strict"], provider=original["provider"], model=original["model"],
                    schedule=schedule)
    return manifest, moves, corpora["archive"], controls


def _summary(rows):
    summary = drafts._summary(rows)
    summary["tokens_per_valid"] = ratio(summary["usage"]["tokens"], summary["valid"])
    return summary


def _compare(rows):
    return dict(pairs=len(rows) // 2,
                paired_first_pass=drafts._paired(rows, "first_pass_valid", MODES),
                paired_final=drafts._paired(rows, "valid", MODES),
                by_mode={mode: _summary([r for r in rows if r["mode"] == mode]) for mode in MODES})


def run(directory, run_dir, baseline, output=None, *, live=False, resume=False, workers=1):
    if not 1 <= workers <= 8 or (resume and not live) or (live and not output):
        raise ValueError("Use 1–8 workers. Live runs require an output directory. Resume requires live.")
    manifest, moves, corpora, controls = _prepare(directory, run_dir, baseline)
    schedule = manifest["schedule"]
    report = dict(live=live, pairs=len(schedule), reused_strict=len(controls), max_new_calls=2 * len(schedule),
                  operations=dict(Counter(t["revision"] for t in schedule)), semantic_support_evaluated=False)
    if not live:
        report["baseline"] = _summary(list(controls.values()))
        if output:
            output.mkdir(parents=True, exist_ok=False)
            write_json(output / "preview.json", manifest | report)
        return report

    journal = Journal(output, manifest, resume)
    # Validate every saved statement before spending anything on missing tasks.
    saved = {}
    if resume:
        for task in schedule:
            key = task["pair"]
            path = journal.directory / f"{key}-separate.json"
            if path.exists():
                result = read_record(path, journal.signature)
                checked_answer(task, result, moves[key], manifest["model"])
                saved[key] = task | result
    client = None
    if len(saved) < len(schedule):
        client = ModelClient.configure(manifest["provider"], manifest["model"], live=True)

    def generate(task):
        key, move = task["pair"], moves[task["pair"]]
        if key in saved:
            return saved[key]

        def attempt():
            result = drafts._attempt(client, move, corpora[task["speaker"]], "separate",
                                     graph_meter=graphs._GraphMeter(client, task))
            # One journal write includes both parts or neither. No live debate state is updated.
            result["public_revision"] = _public_revision(move) if result["valid"] else None
            return result

        result = journal.get(f"{key}-separate", attempt)
        checked_answer(task, result, move, manifest["model"])
        return task | result

    with ThreadPoolExecutor(max_workers=workers) as pool:
        first = generate(schedule[0])
        if not resume and first["usage"]["request_errors"]:
            raise ValueError("Initial request failed. Check the provider before resuming recorded trials.")
        generated = [first, *pool.map(generate, schedule[1:])]
    rows = [row for candidate in generated for row in (controls[candidate["pair"]], candidate)]
    report.update(_compare(rows))
    report["new_usage"] = report["by_mode"]["separate"]["usage"]
    report["verified_public_statements"] = sum(r["public_revision"] is not None for r in generated)
    report["previous_binding_failures"] = dict(Counter(
        r["final_error"] or "valid" for r in generated if controls[r["pair"]]["final_error"] == "revision_binding"))
    report["repeated_statement_in_graph"] = sum(
        any(n["text"] == r["public_revision"]["statement"] for n in r["answer"]["argument"]["nodes"])
        for r in generated if r["valid"])
    for dimension in ("revision", "act"):
        report["by_" + dimension] = {
            value: _compare([r for r in rows if r[dimension] == value])
            for value in dict.fromkeys(r[dimension] for r in rows)}
    _jsonl(output / "per_attempt.jsonl", rows)
    write_json(output / "summary.json", report)
    return report


def configure(parser):
    parser.add_argument("--dataset", required=True, type=Path, help="Frozen dialogue-dataset directory")
    parser.add_argument("--run", dest="run_dir", required=True, type=Path, help="Matched debate archive used in P1")
    parser.add_argument("--baseline", required=True, type=Path, help="Completed dialogue-graphs run with strict records")
    parser.add_argument("--output", type=Path, help="New output directory or existing run with --resume")
    parser.add_argument("--workers", type=int, default=1, help="Concurrent speaker trials (1–8)")
    parser.add_argument("--live", action="store_true", help="Pay for separate-statement answers only")
    parser.add_argument("--resume", action="store_true", help="Reuse recorded attempts, including failures")


def main(args):
    try:
        with redirect_stdout(sys.stderr):
            result = run(args.dataset, args.run_dir, args.baseline, args.output,
                         live=args.live, resume=args.resume, workers=args.workers)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        args.parser.error(str(exc))
    overview = {k: v for k, v in result.items() if k not in ("by_act", "by_revision")}
    print(json.dumps(overview, indent=2, ensure_ascii=False))
