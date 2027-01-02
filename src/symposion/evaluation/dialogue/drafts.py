"""Compare two cited claim formats at a fixed speaker decision, without grading content."""

import json
import sys
from collections import Counter
from contextlib import redirect_stdout
from http.client import HTTPException
from pathlib import Path

from symposion.instrumentation import Meter
from symposion.knowledge.corpus import Corpus
from symposion.mas.runner import corpus_path
from symposion.models.client import ModelClient

from ..shared.costs import ratio, totals
from ..shared.digest import json_digest
from ..shared.reports import write_json
from . import contrasts, dataset
from .ablation import REPAIR_POLICY, Journal, _jsonl
from .diagnostics import failure_code, issue_counts


FORMATS = ("v5", "tagged")


class _RetrySpent(RuntimeError):
    """A conflict retry already used the correction slot."""


class _DraftMeter(Meter):
    """Enforce a single retry even if the first request returned conflicting calls."""

    def _context(self, request):
        fields = request["tools"][0]["function"]["parameters"]["properties"]
        if set(fields) != {"draft", "questions"}:
            raise ValueError("Expected a fixed-focus draft")
        return json_digest([request["messages"][1:], fields["questions"]])

    def complete(self, request):
        if len(self.usage) >= 2:
            raise _RetrySpent
        if [t["function"]["name"] for t in request["tools"]] != ["answer"]:
            raise ValueError("Fixed draft trials allow only the answer tool")
        if not self.usage:
            self.context_digest = self._context(request)
        return super().complete(request)


def _attempt(client, move, corpus, mode, *, graph_meter=None):
    access, ctx, reading, decision, revision = move
    meter = graph_meter or _DraftMeter(client, agent_id=ctx.agent_id, stage="fixed_draft")
    reasons, metrics = [], {}
    answer = None
    try:
        answer = contrasts._answer(meter, access, ctx, reading, decision, revision,
                                   graph_meter is not None, corpus, reasons, tagged=mode == "tagged",
                                   relaxed=mode == "relaxed", separate_revision=mode == "separate",
                                   correction_metrics=metrics)
        error = None
    except _RetrySpent:
        error = failure_code(reasons.pop())
        metrics.clear()
    except (ValueError, RuntimeError, OSError, HTTPException) as exc:
        if not meter.usage:
            raise
        error = "request_error" if meter.errors else failure_code(f"{type(exc).__name__}: {exc}")
    retry = len(meter.usage) > 1
    first = failure_code(reasons[0]) if reasons else ("conflicting_calls" if retry else error)
    if graph_meter is not None:
        metrics["answer"] = answer
    return dict(context_digest=meter.context_digest, first_pass_valid=not retry and error is None,
                valid=error is None, retried=retry, first_error=first, final_error=error,
                usage=meter.report(), **metrics)


def _summary(rows):
    n = len(rows)
    first = sum(r["first_pass_valid"] for r in rows)
    valid = sum(r["valid"] for r in rows)
    return dict(tasks=n, first_pass_valid=first, first_pass_rate=ratio(first, n),
                retries=sum(r["retried"] for r in rows), recovered=valid - first,
                valid=valid, valid_rate=ratio(valid, n),
                first_errors=dict(Counter(r["first_error"] for r in rows if r["first_error"])),
                final_errors=dict(Counter(r["final_error"] for r in rows if r["final_error"])),
                draft_issues=issue_counts(rows), usage=totals([r["usage"] for r in rows]))


def _paired(rows, metric, formats=FORMATS):
    pairs = {}
    for row in rows:
        pairs.setdefault(row["pair"], {})[row["mode"]] = row[metric]
    counts = Counter()
    for values in pairs.values():
        passed = [mode for mode in formats if values[mode]]
        if len(passed) == 1:
            counts["only_" + passed[0]] += 1
        else:
            counts["both" if passed else "neither"] += 1
    return dict(counts)


def run(directory, output=None, *, live=False, resume=False):
    plan, inputs, labels = dataset.load_dataset(directory)
    if plan["dataset_digest"] != dataset.build_dataset()[0]["dataset_digest"]:
        raise ValueError("Expected the current frozen dialogue pilot")
    settings = plan["debate_settings"]
    corpora = {key: Corpus(corpus_path(key, False)) for key in plan["agents"]}
    moves, schedule = {}, []
    for row, label in zip(inputs, labels, strict=True):
        if label["score_scope"] != "focus":
            continue
        access = dataset.access_from_input(row)
        for ctx, reading, decision, revision in contrasts._fixed_moves(row, label, access):
            pair = f'{row["id"]}-{decision.act.value}'
            order = FORMATS if len(moves) % 2 == 0 else FORMATS[::-1]
            moves[pair] = (access, ctx, reading, decision, revision)
            schedule.extend(dict(pair=pair, mode=mode, speaker=ctx.agent_id) for mode in order)

    manifest = dict(experiment="dialogue_drafts_v1", repair_policy=REPAIR_POLICY,
                    dataset_digest=plan["dataset_digest"], provider=settings["provider"],
                    model=settings["model"], schedule=schedule,
                    corpora={key: c.fingerprint() for key, c in corpora.items()})
    report = dict(live=live, pairs=len(moves), tasks=len(schedule), max_calls=2 * len(schedule))
    if not live:
        if resume:
            raise ValueError("Resume requires a live experiment")
        preview = dict(**report, **manifest)
        if output:
            output.mkdir(parents=True, exist_ok=False)
            write_json(output / "preview.json", preview)
        return preview
    if not output:
        raise ValueError("Live draft comparison requires an output directory")
    client = ModelClient.configure(manifest["provider"], manifest["model"], live=True)
    journal = Journal(output, manifest, resume)
    rows, contexts = [], {}
    for task in schedule:
        key, mode = task["pair"], task["mode"]
        result = journal.get(f"{key}-{mode}", lambda: _attempt(
            client, moves[key], corpora[task["speaker"]], mode))
        if contexts.setdefault(key, result["context_digest"]) != result["context_digest"]:
            raise ValueError("Different speaker contexts in a draft pair")
        rows.append(dict(**task, **result))
    report.update(by_format={mode: _summary([r for r in rows if r["mode"] == mode]) for mode in FORMATS},
                  paired_first_pass=_paired(rows, "first_pass_valid"), paired_final=_paired(rows, "valid"),
                  total_usage=totals([r["usage"] for r in rows]))
    _jsonl(output / "per_attempt.jsonl", rows)
    write_json(output / "summary.json", report)
    return report


def configure(parser):
    parser.add_argument("--dataset", required=True, type=Path, help="Frozen dialogue-dataset directory")
    parser.add_argument("--output", type=Path, help="New comparison directory or an existing run with --resume")
    parser.add_argument("--live", action="store_true", help="Generate one paid answer per task and format")
    parser.add_argument("--resume", action="store_true", help="Reuse recorded attempts including failures")


def main(args):
    try:
        with redirect_stdout(sys.stderr):
            result = run(args.dataset, args.output, live=args.live, resume=args.resume)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        args.parser.error(str(exc))
    print(json.dumps(result, indent=2))
