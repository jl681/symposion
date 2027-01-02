"""Compare graph requirements at fixed speaker decisions without publishing a debate."""

import json
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout
from dataclasses import asdict
from pathlib import Path

from symposion.knowledge.corpus import Corpus
from symposion.mas.config import PROFILES
from symposion.mas.deliberation.acts import ActDecision, DialogueAct, dialogue_only
from symposion.mas.deliberation.understanding import PeerReading
from symposion.mas.persistence.serialization import decode_revision
from symposion.mas.runner import corpus_path
from symposion.models.client import ModelClient

from ..shared.costs import totals
from ..shared.digest import json_digest
from ..shared.reports import write_json
from . import contrasts, dataset, drafts
from .ablation import REPAIR_POLICY, RESPONSE_CONTRACT, Journal, _jsonl
from .archive import load_run, read_record

MODES = ("strict", "relaxed")


def archived_turns(directory, archive):
    """Restore each response prefix, preserving incomplete decisions for diagnosis."""
    signature = json_digest(archive.manifest)
    for trial, status in archive.trials.items():
        if "usage" not in status:
            raise ValueError("Expected a complete matched run")
        rows = read_record(directory / "records" / f"{trial}.json", signature)
        for row in rows[2:]:
            result, n = row["result"], row["round_id"]
            actor = result["agent_id"]
            key = f"{trial}-r{n}-{actor}"
            prior = [r for r in rows if r["round_id"] < n]
            before = next(r["beliefs_after"] for r in reversed(prior) if r["result"]["agent_id"] == actor)
            public = dict(id=key, question=row["question"], reader=actor, next_round=n,
                          messages=[r["message"] for r in prior])
            access = dataset.access_from_input(public)
            if row["inbox_ids"] != [m.id for m in access.inbox(actor)]:
                raise ValueError("Recorded inbox differs from committed prefix")
            ctx = reading = decision = revision = None
            if result["reading"] is not None:
                reading = PeerReading(**result["reading"])
                ctx = contrasts._context(public, access, reading.message_id)
                reading.check(actor, ctx.target)
            if result["revision"] is not None:
                if reading is None or result["revision"]["before"] != before:
                    raise ValueError("Proposal differs from the speaker's committed beliefs or focus")
                revision = decode_revision(result["revision"], reading)
                if json_digest(asdict(revision)) != json_digest(result["revision"]):
                    raise ValueError("Proposal differs from the speaker's committed beliefs or focus")
            if result["decision"] is not None:
                if revision is None:
                    raise ValueError("Act without a revision decision")
                choice = result["decision"]
                decision = ActDecision(DialogueAct(choice["act"]), choice["reason"], choice["goal"])
            yield key, row, before, (access, ctx, reading, decision, revision)


def _context_digest(request):
    fields = request["tools"][0]["function"]["parameters"]["properties"]
    return json_digest([request["messages"][1:], fields.get("questions")])


class _Captured(Exception):
    """Stop before the first model call, even in a live run."""


class _Preview:
    def __init__(self, model):
        self.model = model

    def complete(self, request):
        if [t["function"]["name"] for t in request["tools"]] != ["answer"]:
            raise ValueError("Graph comparison requires an answer-only turn")
        raise _Captured(request)


def _preview(move, corpus, model, mode):
    try:
        contrasts._answer(_Preview(model), *move, True, corpus, [], relaxed=mode == "relaxed",
                          separate_revision=mode == "separate")
    except _Captured as captured:
        return captured.args[0]
    raise ValueError("Expected a speaker request")


class _GraphMeter(drafts._DraftMeter):
    def __init__(self, client, task):
        super().__init__(client, agent_id=task["speaker"], stage="fixed_graph")
        self.task = task

    def _context(self, request):
        if json_digest(request) != self.task["request_digest"]:
            raise ValueError("The initial speaker request changed after preflight")
        return _context_digest(request)


def _schedule(moves, corpora, model):
    schedule = []
    for index, (key, move) in enumerate(moves.items()):
        _, ctx, reading, decision, revision = move
        source = "synthetic" if key.startswith("S") else "archive"
        compact = dialogue_only(decision.act, revision)
        evidence = "none" if compact else ("fixture" if source == "synthetic" else "reconstructed")
        shared = None
        for mode in (MODES if index % 2 == 0 else MODES[::-1]):
            request = _preview(move, corpora[source][ctx.agent_id], model, mode)
            payload = json.loads(request["messages"][-1]["content"])
            digest = _context_digest(request)
            if shared is not None and digest != shared:
                raise ValueError("Paired speaker contexts or question constraints differ")
            shared = digest
            schedule.append(dict(pair=key, mode=mode, source=source, speaker=ctx.agent_id, round=ctx.round_id,
                                 target=reading.message_id, focus=reading.focus_ref, act=decision.act.value,
                                 revision=revision.operation.value if revision.operation else None,
                                 evidence=evidence, passages=payload["citable_passage_ids"],
                                 context_digest=digest, request_digest=json_digest(request)))
    return schedule


def _comparison(rows):
    result = dict(pairs=len(rows) // 2,
                  paired_first_pass=drafts._paired(rows, "first_pass_valid", MODES),
                  paired_final=drafts._paired(rows, "valid", MODES), by_mode={})
    for mode in MODES:
        group = [r for r in rows if r["mode"] == mode]
        graphs = [r["answer"]["argument"] for r in group if r["valid"]]
        # A decision failure only reopens the whole draft when the graph also failed.
        joint = [r for r in group if r["first_error"] == "endorsement" and r.get("correction_scope") == "draft"]
        result["by_mode"][mode] = dict(
            **drafts._summary(group),
            joint_repairs=len(joint), joint_recovered=sum(r["valid"] for r in joint),
            with_observations=sum(any(n["role"] == "observation" for n in g["nodes"]) for g in graphs),
            with_unknown=sum(bool(g.get("unknown_refs")) for g in graphs),
            without_thesis=sum(all(n["role"] != "thesis" for n in g["nodes"]) for g in graphs))
    return result


def prepare(directory, run_dir):
    """Reconstruct the complete P1 schedule from verified inputs, without model calls."""
    archive = load_run(run_dir) if run_dir else None
    return prepare_inputs(directory, archive, archived_turns(run_dir, archive) if archive else ())


def prepare_inputs(directory, archive, turns):
    """Reuse a verified set of original decisions when constructing fixed trials."""
    plan, inputs, labels = dataset.load_dataset(directory)
    if plan["dataset_digest"] != dataset.build_dataset()[0]["dataset_digest"]:
        raise ValueError("Expected the current frozen dialogue pilot")
    settings = plan["debate_settings"]
    corpora = {"synthetic": {a: Corpus(corpus_path(a, False)) for a in plan["agents"]}}
    moves, skipped = {}, []
    for row, label in zip(inputs, labels, strict=True):
        if label["score_scope"] == "focus":
            access = dataset.access_from_input(row)
            for move in contrasts._fixed_moves(row, label, access):
                moves[f'{row["id"]}-{move[2].act.value}'] = (access, *move)
    if archive:
        corpora["archive"] = {a: Corpus(corpus_path(a, True)) for a in plan["agents"]}
        old = archive.manifest
        if (old["dataset_digest"] != plan["dataset_digest"] or old["settings"] != settings
                or old["profiles"] != [asdict(PROFILES[a]) for a in plan["agents"]]
                or old["corpora"] != {a: c.fingerprint() for a, c in corpora["archive"].items()}
                or any("usage" not in t for t in archive.trials.values())):
            raise ValueError("Expected a complete matched run with the same dataset, profiles and corpora")
        for key, _, _, move in turns:
            if move[3] is None:
                skipped.append(key)
            else:
                moves[key] = move
    schedule = _schedule(moves, corpora, settings["model"])
    manifest = dict(experiment="dialogue_graphs_v1", repair_policy=REPAIR_POLICY, strict=RESPONSE_CONTRACT,
                    dataset_digest=plan["dataset_digest"], archive_digest=archive.digest if archive else None,
                    provider=settings["provider"], model=settings["model"], skipped_before_answer=skipped,
                    schedule=schedule)
    return manifest, moves, corpora


def run(directory, output=None, *, run_dir=None, live=False, resume=False, workers=1):
    if not 1 <= workers <= 8 or (resume and not live) or (live and not output):
        raise ValueError("Use 1–8 workers. Live runs require an output directory. Resume requires live.")
    manifest, moves, corpora = prepare(directory, run_dir)
    schedule = manifest["schedule"]
    report = dict(live=live, pairs=len(moves), tasks=len(schedule), max_calls=2 * len(schedule),
                  pairs_by_evidence=dict(Counter(t["evidence"] for t in schedule if t["mode"] == "strict")),
                  skipped_before_answer=manifest["skipped_before_answer"])
    if not live:
        if output:
            output.mkdir(parents=True, exist_ok=False)
            write_json(output / "preview.json", manifest | report)
        return report
    journal = Journal(output, manifest, resume)
    client = ModelClient.configure(manifest["provider"], manifest["model"], live=True)

    def generate(task):
        key, mode = task["pair"], task["mode"]
        corpus = corpora[task["source"]][task["speaker"]]
        result = journal.get(f"{key}-{mode}", lambda: drafts._attempt(
            client, moves[key], corpus, mode, graph_meter=_GraphMeter(client, task)))
        if result["context_digest"] != task["context_digest"]:
            raise ValueError("Speaker context differs from the frozen task")
        return task | result

    with ThreadPoolExecutor(max_workers=workers) as pool:
        # Check both tool formats before sending the remaining batch.
        rows = list(pool.map(generate, schedule[:2]))
        if not resume and any(r["usage"]["request_errors"] for r in rows):
            raise ValueError("Initial request failed. Check the provider before resuming recorded trials.")
        rows.extend(pool.map(generate, schedule[2:]))
    _jsonl(output / "per_attempt.jsonl", rows)
    report.update(**_comparison(rows), total_usage=totals([r["usage"] for r in rows]))
    for dimension in ("source", "act", "evidence", "revision"):
        report["by_" + dimension] = {
            value or "none": _comparison([r for r in rows if r[dimension] == value])
            for value in dict.fromkeys(r[dimension] for r in rows)}
    write_json(output / "summary.json", report)
    return report


def configure(parser):
    parser.add_argument("--dataset", required=True, type=Path, help="Frozen dialogue-dataset directory")
    parser.add_argument("--run", dest="run_dir", type=Path, help="Include decisions from a matched debate archive")
    parser.add_argument("--output", type=Path, help="New output directory or existing run with --resume")
    parser.add_argument("--workers", type=int, default=1, help="Concurrent speaker trials (1–8)")
    parser.add_argument("--live", action="store_true", help="Generate both replies per pair with paid model calls")
    parser.add_argument("--resume", action="store_true", help="Skip recorded attempts, including failures")


def main(args):
    try:
        with redirect_stdout(sys.stderr):
            result = run(args.dataset, args.output, run_dir=args.run_dir, live=args.live,
                         resume=args.resume, workers=args.workers)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        args.parser.error(str(exc))
    # The full breakdowns by source, act, evidence and revision stay in summary.json.
    overview = {k: v for k, v in result.items() if not k.startswith("by_") or k == "by_mode"}
    print(json.dumps(overview, indent=2, ensure_ascii=False))
