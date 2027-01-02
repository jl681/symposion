"""Run matched debates and isolated decision controls, with offline preflight."""

import json
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout
from dataclasses import asdict
from pathlib import Path

from symposion.agent.philosopher import validate_corpus
from symposion.knowledge.corpus import Corpus
from symposion.mas.config import PROFILES
from symposion.mas.runner import corpus_path
from symposion.mas.runtime import Participant
from symposion.models.client import ModelClient

from ..shared.costs import totals
from ..shared.digest import json_digest
from ..shared.reports import write_json
from . import contrasts, dataset, matched
from .archive import load_run, read_record
from .transcript import audit_transcript


RESPONSE_CONTRACT = "argument_draft_v5"
REPAIR_POLICY = "joint_draft_v1"


class Journal:
    """One atomic result per paid unit. Retain recorded failures on resume."""

    def __init__(self, output, manifest, resume):
        self.directory = output / "records"
        self.signature = json_digest(manifest)
        if resume:
            saved = json.loads((output / "manifest.json").read_text(encoding="utf-8"))
            if saved != manifest or not self.directory.is_dir():
                raise ValueError("Resume requires the same dataset, experiment, repair policy, model and corpora")
            for path in self.directory.glob("*.json"):
                read_record(path, self.signature)
        else:
            output.mkdir(parents=True, exist_ok=False)
            self.directory.mkdir()
            write_json(output / "manifest.json", manifest)

    def get(self, key, generate):
        path = self.directory / f"{key}.json"
        if path.exists():
            return read_record(path, self.signature)
        print(f"Running {key}", file=sys.stderr, flush=True)
        result = generate()
        write_json(path, dict(result=result, digest=json_digest([self.signature, key, result])))
        return read_record(path, self.signature)


def _jsonl(path, rows):
    temp = path.with_suffix(".tmp")
    with temp.open("w", encoding="utf-8") as stream:
        for row in rows:
            print(json.dumps(row, ensure_ascii=False), file=stream)
    temp.replace(path)


def _opening(block, participants, client, journal, retries):
    key, question = block["opening_id"], block["question"]
    attempts = []
    for i in range(3):
        record_id = key if i == 0 else f"{key}-retry-{i}"
        if i > retries and not (journal.directory / f"{record_id}.json").exists():
            break
        pair = journal.get(record_id, lambda: matched.generate_openings(question, participants, client))
        source = audit_transcript(pair)
        complete = source["committed_rounds"] == 1
        digest = matched.opening_digest(pair) if complete else None
        attempts.append(dict(opening_id=key, record_id=record_id, complete=complete,
                             opening_digest=digest, execution=source["execution"]))
        if complete:
            break
    return attempts, pair if complete else None


def _block(block, participants, client, journal, folder, retries, frozen):
    key, question = block["opening_id"], block["question"]
    if frozen is None:
        attempts, pair = _opening(block, participants, client, journal, retries)
    else:
        pair = frozen[key]
        attempts = [dict(opening_id=key, replayed=True, complete=pair is not None,
                         opening_digest=matched.opening_digest(pair) if pair else None)]
    digest = attempts[-1]["opening_digest"]
    trials = []
    for trial in block["trials"]:
        if pair is None:
            trials.append(dict(**trial, opening_id=key, status="blocked_opening"))
            continue
        policy = dataset.POLICIES[trial["policy"]]
        rows = journal.get(trial["id"], lambda: matched.replay(question, participants, client, pair, policy))
        trials.append(matched.trial_report(block, trial, rows, digest))
        _jsonl(folder / f'{trial["id"]}.jsonl', rows)
    return attempts, trials


def _debates(plan, participants, client, journal, output, pool, retries, frozen):
    folder = output / "transcripts"
    folder.mkdir(exist_ok=True)
    blocks = list(pool.map(lambda b: _block(b, participants, client, journal, folder, retries, frozen),
                           plan["opening_blocks"]))
    openings = [o for attempts, _ in blocks for o in attempts]
    trials = [t for _, rows in blocks for t in rows]
    _jsonl(output / "openings.jsonl", openings)
    _jsonl(output / "per_trial.jsonl", trials)
    usage = [item["execution"]["total_usage"] for item in openings + trials if "execution" in item]
    failed = [t["response_failures"] for t in trials if t.get("response_failures")]
    modes = Counter()
    for trial in trials:
        modes.update(trial.get("act_aware_modes", {}))
    return dict(opening_attempts=sum(not o.get("replayed") for o in openings),
                openings_completed=sum(o["complete"] for o in openings),
                trials=dict(Counter(t["status"] for t in trials)),
                selector_attempts=sum(t.get("selector_attempts", 0) for t in trials),
                act_aware_modes=dict(modes),
                debates_failed_by_round=dict(Counter(str(group[0]["round_id"]) for group in failed)),
                speaker_failures=dict(Counter(f["reason"] for group in failed for f in group)),
                committed_responses=sum(t.get("committed_responses", 0) for t in trials),
                by_policy={p: dict(Counter(t["status"] for t in trials if t["policy"] == p))
                           for p in plan["policies"]},
                complete_blocks=sum(all(t["status"] == "completed" for t in rows) for _, rows in blocks),
                usage=totals(usage))


def run(directory, output=None, *, live=False, resume=False, workers=1, suite="all", opening_retries=0,
        reuse_openings=None):
    plan, inputs, labels = dataset.load_dataset(directory)
    if plan["dataset_digest"] != dataset.build_dataset()[0]["dataset_digest"]:
        raise ValueError("Expected the current frozen dialogue pilot")
    if not 1 <= workers <= 6 or suite not in ("debates", "controls", "all") or opening_retries not in (0, 1, 2):
        raise ValueError("Invalid ablation suite, worker count or opening retry limit")
    source = None
    if reuse_openings is not None:
        if suite != "debates" or opening_retries:
            raise ValueError("Reusing openings requires --suite debates and no opening retries")
        source = load_run(reuse_openings)
        if (source.manifest["dataset_digest"] != plan["dataset_digest"]
                or source.manifest["settings"] != plan["debate_settings"]
                or source.manifest["openings"] != plan["opening_blocks"]):
            raise ValueError("Opening source differs from the frozen dialogue pilot")
        origin = source.opening_source()
    controls = contrasts.preview(inputs, labels) if suite in ("controls", "all") else None
    if not live:
        if resume:
            raise ValueError("Resume requires a live experiment")
        report = dict(live=False, dataset_digest=plan["dataset_digest"], suite=suite,
                      response_contract=RESPONSE_CONTRACT, repair_policy=REPAIR_POLICY,
                      schedule=plan["summary"], policies=plan["policies"], opening_retries=opening_retries,
                      controls=controls)
        if source:
            report["opening_source"] = origin
        if output:
            output.mkdir(parents=True, exist_ok=False)
            write_json(output / "preview.json", report)
        return report
    if not output:
        raise ValueError("Live ablation requires an output directory")
    settings = plan["debate_settings"]
    client = ModelClient.configure(settings["provider"], settings["model"], live=True)
    participants = tuple(Participant(PROFILES[a], Corpus(corpus_path(a, True))) for a in plan["agents"])
    for participant in participants:
        validate_corpus(participant.profile, participant.corpus)
    manifest = dict(experiment="dialogue_ablation_v1", response_contract=RESPONSE_CONTRACT,
                    repair_policy=REPAIR_POLICY, dataset_digest=plan["dataset_digest"],
                    settings=settings, policies=plan["policies"], openings=plan["opening_blocks"],
                    profiles=[asdict(p.profile) for p in participants],
                    corpora={p.profile.agent_id: p.corpus.fingerprint() for p in participants})
    if source:
        if any(manifest[key] != source.manifest[key] for key in ("profiles", "corpora")):
            raise ValueError("Opening source requires identical profiles and corpora")
        manifest["opening_source"] = origin
    journal = Journal(output, manifest, resume)
    if controls is not None and journal.get("control-plan", lambda: controls) != controls:
        raise ValueError("Changed fixed interventions")
    report = dict(live=True, dataset_digest=plan["dataset_digest"], suite=suite)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        if suite in ("debates", "all"):
            report["debates"] = _debates(plan, participants, client, journal, output, pool, opening_retries,
                                         source.pairs if source else None)
        if controls is not None:
            report["controls"], tables = contrasts.run_controls(plan, inputs, labels, client, journal, pool)
            for name, rows in tables.items():
                _jsonl(output / f"{name}.jsonl", rows)
    report["total_usage"] = totals([report[key]["usage"] for key in ("debates", "controls") if key in report])
    write_json(output / "summary.json", report)
    return report


def configure(parser):
    parser.add_argument("--dataset", required=True, type=Path, help="Frozen dialogue-dataset directory")
    parser.add_argument("--output", type=Path, help="New experiment directory or an existing run with --resume")
    parser.add_argument("--live", action="store_true", help="Use the pilot's paid generation model")
    parser.add_argument("--resume", action="store_true", help="Reuse saved attempts, including failures")
    parser.add_argument("--reuse-openings", type=Path,
                        help="Replay verified original openings and initial beliefs in the debates suite")
    parser.add_argument("--workers", type=int, default=1, help="Concurrent independent blocks (1 to 6)")
    parser.add_argument("--opening-retries", type=int, choices=(0, 1, 2), default=0,
                        help="Additional whole-pair attempts per failed opening slot, including past retries")
    parser.add_argument("--suite", choices=("all", "debates", "controls"), default="all")


def main(args):
    try:
        with redirect_stdout(sys.stderr):
            report = run(args.dataset, args.output, live=args.live, resume=args.resume,
                         workers=args.workers, suite=args.suite, opening_retries=args.opening_retries,
                         reuse_openings=args.reuse_openings)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        args.parser.error(str(exc))
    print(json.dumps(report, indent=2))
