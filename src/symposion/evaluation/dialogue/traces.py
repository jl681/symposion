"""Reconstruct decision traces and prepare blind response inputs without calling a model."""

import json
from collections import Counter
from pathlib import Path

from ..shared.digest import json_digest
from ..shared.reports import write_json
from . import drafts, graphs, revisions
from .ablation import _jsonl
from .archive import load_run, read_record
from .trace_views import blind_response, private_trace

TABLES = ("private/traces.jsonl", "private/attempts.jsonl", "blind.jsonl")


def _fixed_records(directory, manifest, moves, corpora):
    signature = json_digest(manifest)
    if json_digest(json.loads((directory / "manifest.json").read_text(encoding="utf-8"))) != signature:
        raise ValueError("Fixed task schedule differs from the reconstructed requests")
    for task in manifest["schedule"]:
        key = task["pair"]
        name = f'{key}-{task["mode"]}'
        move = moves[key]
        result = read_record(directory / "records" / f"{name}.json", signature)
        action = revisions.checked_answer(task, result, move, manifest["model"])
        # Blind IDs also determine the presentation order. The pairing key stays private.
        digest = json_digest([signature, name, result])
        attempt = dict(task, record_digest=digest, valid=result["valid"], retried=result["retried"],
                       first_error=result["first_error"], final_error=result["final_error"],
                       correction_scope=result.get("correction_scope"), usage=result["usage"],
                       sample_id=json_digest(["blind_response_v1", digest]) if action else None)
        view = None
        if action:
            access, ctx, _, _, revision = move
            corpus = corpora[task["source"]][task["speaker"]]
            attempt["endorsed_refs"] = action.endorsed_refs
            attempt["unknown_refs"] = getattr(action.argument, "unknown_refs", ())
            if task["mode"] == "separate":
                statement = result["public_revision"]["statement"]
            else:
                node = revision.output_node(action.argument)
                statement = node.text if node else None
            view = blind_response(attempt["sample_id"], ctx.question, task, access, corpus, action, statement)
        yield attempt, view


def _fixed(dataset, archive, turns, graph_dir, revision_dir):
    """The strict P1 records also serve as P1.5 controls. Read each into the index once."""
    p1, moves, corpora = graphs.prepare_inputs(dataset, archive, turns)
    sources = dict(graphs=json_digest(p1))
    records = list(_fixed_records(graph_dir, p1, moves, corpora))
    if revision_dir:
        p15, _, _, _ = revisions.prepare_comparison(p1, moves, corpora, graph_dir)
        sources["revisions"] = json_digest(p15)
        records.extend(_fixed_records(revision_dir, p15, moves, corpora))
    return sources, records


def _coverage(rows):
    acts = {r["pair"]: r["act"] for r in rows}
    covered = {r["pair"] for r in rows if r["valid"]}
    return dict(tasks=len(acts), attempts=len(rows), tasks_with_candidate=len(covered),
                candidates=sum(r["valid"] for r in rows),
                missing_by_act=dict(Counter(act for key, act in acts.items() if key not in covered)))


def _summary(traces, attempts):
    summary = dict(response_opportunities=len(traces),
                   complete_decisions=sum(t["decision"] is not None for t in traces),
                   outcomes=dict(Counter(t["status"] for t in traces)),
                   failures_by_stage=dict(Counter(t["failure_stage"] for t in traces if t["failure_stage"])),
                   semantic_grades_pending=True)
    if attempts:
        summary["fixed"] = _coverage(attempts)
        summary["by_source"] = {s: _coverage([r for r in attempts if r["source"] == s])
                                for s in ("archive", "synthetic")}
        for mode in ("relaxed", "separate"):
            keys = {r["pair"] for r in attempts if r["mode"] == mode}
            if keys:
                modes = ("strict", mode)
                pairs = [r for r in attempts if r["pair"] in keys and r["mode"] in modes]
                summary[f"strict_vs_{mode}"] = drafts._paired(pairs, "valid", modes)
                for source, coverage in summary["by_source"].items():
                    subset = [r for r in pairs if r["source"] == source]
                    if subset:
                        coverage[f"strict_vs_{mode}"] = drafts._paired(subset, "valid", modes)
    return summary


def _manifest(sources, traces, attempts, blind):
    ids = [t["id"] for t in traces]
    keys = [(r["pair"], r["mode"]) for r in attempts]
    samples = [r["sample_id"] for r in attempts if r["valid"]]
    if (len(set(ids)) != len(ids) or len(set(keys)) != len(keys) or len(set(samples)) != len(samples)
            or sorted(samples) != [r["id"] for r in blind]):
        raise ValueError("Duplicate or unmatched decision trace, attempt or blind response")
    if "graphs" in sources:
        expected = {t["id"] for t in traces if t["decision"] is not None}
        if {r["pair"] for r in attempts if r["source"] == "archive"} != expected:
            raise ValueError("Missing or unexpected historical speaker task")
    tables = {name: dict(rows=len(rows), digest=json_digest(rows))
              for name, rows in zip(TABLES, (traces, attempts, blind), strict=True)}
    plan = dict(dataset="dialogue_traces", version=1, sources=sources, tables=tables,
                summary=_summary(traces, attempts))
    return dict(plan, dataset_digest=json_digest(plan))


def load_dataset(directory):
    """Recheck all three projections before linking blind results to private decisions."""
    saved = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    tables = [[json.loads(line) for line in (directory / name).read_text(encoding="utf-8").splitlines()]
              for name in TABLES]
    if saved != _manifest(saved["sources"], *tables):
        raise ValueError("Changed decision trace dataset")
    return saved, *tables


def run(run_dir, output=None, *, dataset=None, graph_dir=None, revision_dir=None):
    if bool(dataset) != bool(graph_dir) or (revision_dir and not graph_dir):
        raise ValueError("Use --dataset and --graphs together before adding --revisions")
    archive = load_run(run_dir)
    sources = dict(archive=archive.digest, dataset=archive.manifest["dataset_digest"])
    turns = list(graphs.archived_turns(run_dir, archive))
    diagnostics = {f'{t["trial_id"]}-r{t["round_id"]}-{t["speaker"]}': t
                   for t in archive.turns if t["round_id"] > 1}
    traces = [private_trace(*turn, diagnostics[turn[0]]) for turn in turns]
    records = []
    if graph_dir:
        fixed_sources, records = _fixed(dataset, archive, turns, graph_dir, revision_dir)
        sources.update(fixed_sources)
    attempts = [a for a, _ in records]
    blind = sorted((view for _, view in records if view is not None), key=lambda r: r["id"])
    manifest = _manifest(sources, traces, attempts, blind)
    if output is not None:
        output.mkdir(parents=True, exist_ok=False, mode=0o700)
        (output / "private").mkdir(mode=0o700)
        for name, rows in zip(TABLES, (traces, attempts, blind), strict=True):
            _jsonl(output / name, rows)
        write_json(output / "manifest.json", manifest)
    return dict(manifest["summary"], dataset_digest=manifest["dataset_digest"])


def configure(parser):
    parser.add_argument("--run", dest="run_dir", required=True, type=Path, help="Matched debate archive")
    parser.add_argument("--dataset", type=Path, help="Frozen dialogue dataset used in the graph comparison")
    parser.add_argument("--graphs", type=Path, help="Completed P1 fixed graph comparison")
    parser.add_argument("--revisions", type=Path, help="Completed P1.5 comparison reusing the P1 controls")
    parser.add_argument("--output", type=Path, help="New directory for private traces and blind inputs")


def main(args):
    try:
        report = run(args.run_dir, args.output, dataset=args.dataset, graph_dir=args.graphs,
                     revision_dir=args.revisions)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        args.parser.error(str(exc))
    print(json.dumps(report, indent=2, ensure_ascii=False))
