"""Compare each speaker's opening and second turn using recorded blind grades offline."""

import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean

from symposion.models.client import ModelClient
from symposion.mas.messages import CHALLENGES

from . import topology_ablation
from . import topology_judge as judge
from .topology_fixed import opening_sample_id
from .reports import write_json
from .topology import PROFILES, TOPOLOGIES

COMMON = ("groundedness", "logical_coherence", "question_quality")
AGENTS = tuple(profile.agent_id for profile in PROFILES)


def _visible(jobs, view, sid):
    _, request = jobs[view, sid]
    return json.loads(request["messages"][1]["content"])


def _index(dataset, jobs):
    manifest = json.loads((dataset / "manifest.json").read_text(encoding="utf-8"))
    rows = [json.loads(line) for line in (dataset / "index.jsonl").read_text(encoding="utf-8").splitlines()]
    slots, expected, blocks = {}, set(), set()
    for row in rows:
        probe, iteration, name = row["probe"], row["iteration"], row["topology"]
        agent, number, sid = row["agent_id"], row["round_id"], row["sample_id"]
        key = probe, iteration, name, agent, number
        stage = {"independent": "self_critique", "decentralized": "objection"}.get(name, "response")
        if (key in slots or name not in TOPOLOGIES or agent not in AGENTS or number not in (1, 2)
                or row["id"] != f"{number}-{agent}" or row["stage"] != ("opening" if number == 1 else stage)
                or row["transcript"] != f"{probe}-{iteration}-{name}.jsonl"
                or row["transcript"] not in manifest["transcripts"]):
            raise ValueError("Invalid or duplicate debate slot")
        slots[key] = row
        blocks.add((probe, iteration))
        if number == 1 and "fixed_inputs_sha256" in manifest:
            if row["status"] != "available" or sid != opening_sample_id(manifest["fixed_inputs_sha256"], row):
                raise ValueError("Mismatched shared opening")
            expected.add(("contributions", sid))
        elif row["status"] == "available":
            if not sid or ("contributions", sid) in expected:
                raise ValueError("Missing or duplicate sample ID")
            expected.add(("contributions", sid))
            if number == 2:
                expected.add(("interactions", sid))
        elif row["status"] not in ("failed", "not_started") or sid is not None:
            raise ValueError("Invalid missing turn")
    if (manifest["version"] != 1 or set(jobs) != expected
            or len(rows) != manifest["counts"]["planned_turns"]
            or len(rows) != len(blocks) * len(TOPOLOGIES) * len(AGENTS) * 2
            or {row["transcript"] for row in rows} != manifest["transcripts"].keys()):
        raise ValueError("Incomplete schedule or dataset/index mismatch")
    for key, row in slots.items():
        if row["round_id"] == 2 and row["status"] == "available":
            opening = slots[key[:-1] + (1,)]["sample_id"]
            if not opening or opening != row["opening_sample_id"]:
                raise ValueError("Response has a mismatched opening")
            first = _visible(jobs, "contributions", opening)
            second = _visible(jobs, "interactions", row["sample_id"])
            if "peer_excerpt" in second:
                topologies = {"centralized"}
            elif "peer_argument" in second:
                topologies = {"hybrid"} if "challenge" in second else {"decentralized"}
                if "communication_ablation" in manifest:
                    topologies = {"hybrid", "decentralized"}
            else:
                topologies = {"independent"}
            if (row["topology"] not in topologies or first["argument"] != second["own_opening"]
                    or first["question"] != second["question"]):
                raise ValueError("Response context differs from the indexed opening")
            if "communication_ablation" in manifest and row["topology"] != "independent":
                peer = next(a for a in AGENTS if a != row["agent_id"])
                opening_id = slots[key[:3] + (peer, 1)]["sample_id"]
                graph = _visible(jobs, "contributions", opening_id)["argument"]
                claims = {n["id"]: n["text"] for n in graph["nodes"] if n["role"] in ("premise", "assumption")}
                target = second.get("source_node")
                if (target not in claims or second.get("challenge") != CHALLENGES["scope"]
                        or second.get("peer_excerpt", claims[target]) != claims[target]
                        or second.get("peer_argument", graph) != graph):
                    raise ValueError("Controlled task differs from the peer opening")
    return slots, sorted(blocks), manifest


def _audit(run, manifest, slots):
    """Join repair reasons only after checking the original transcript digests."""
    reasons = Counter()
    for name, expected in manifest["transcripts"].items():
        if Path(name).name != name:
            raise ValueError("Expected a local transcript name")
        raw = (run / name).read_bytes()
        if hashlib.sha256(raw).hexdigest() != expected:
            raise ValueError(f"Changed transcript: {name}")
        digest = hashlib.sha256(name.encode() + raw).hexdigest()
        for line, text in enumerate(raw.splitlines(), 1):
            event = json.loads(text)
            if "result" not in event:
                continue
            result = event["result"]
            key = (name, event["id"])
            slot = slots[key]
            sid = hashlib.sha256(f"{digest}/{event['id']}".encode()).hexdigest()[:24]
            if event["stage"] == "opening" and "fixed_inputs_sha256" in manifest:
                sid = opening_sample_id(manifest["fixed_inputs_sha256"], slot)
            if (slot["line"] != line or slot["sample_id"] != (sid if result["answer"] else None)
                    or slot.get("error") != result["error"]
                    or slot["correction_count"] != result["metrics"]["correction_count"]):
                raise ValueError(f"Transcript/index mismatch: {name} line {line}")
            reasons.update(result["metrics"]["correction_reasons"])
    return reasons


def _scores(grades, view, sid):
    return {key: entry["score"] for key, entry in grades.get((view, sid), {}).items()}


def _pair(first, second, grades, jobs):
    before, after = first["sample_id"], second["sample_id"]
    opening = _scores(grades, "contributions", before)
    response = _scores(grades, "contributions", after)
    interaction = _scores(grades, "interactions", after)
    if not before:
        status = "opening_" + first["status"]
    elif not after:
        status = "response_" + second["status"]
    elif not opening or not response:
        status = "missing_grade"
    else:
        status = "paired"
    delta = {k: response[k] - opening[k] for k in COMMON} if status == "paired" else {}
    return dict(probe=first["probe"], iteration=first["iteration"], topology=first["topology"],
                agent_id=first["agent_id"], transcript=first["transcript"], status=status,
                opening_sample_id=before, response_sample_id=after,
                opening=opening, response=response, delta=delta, interaction=interaction,
                turns=[dict(status=r["status"], error=r.get("error"), corrections=r.get("correction_count"),
                            missing_question=bool(jobs["contributions", r["sample_id"]][0].fixed_scores)
                            if r["sample_id"] else None) for r in (first, second)])


def _changes(pairs, metric):
    starts = [p["opening"][metric] for p in pairs]
    deltas = [p["delta"][metric] for p in pairs]
    return dict(opening=mean(starts) if starts else None,
                response=mean(p["response"][metric] for p in pairs) if pairs else None,
                delta=mean(deltas) if deltas else None, at_ceiling=starts.count(2),
                improved=sum(d > 0 for d in deltas), unchanged=deltas.count(0),
                declined=sum(d < 0 for d in deltas))


def _group(rows):
    pairs = [r for r in rows if r["delta"]]
    interactions = defaultdict(list)
    for row in rows:
        for key, score in row["interaction"].items():
            interactions[key].append(score)
    return dict(planned=len(rows), paired=len(pairs),
                missing=Counter(r["status"] for r in rows if not r["delta"]),
                missing_interaction_grades=sum(bool(r["response_sample_id"]) and not r["interaction"] for r in rows),
                changes={k: _changes(pairs, k) for k in COMMON},
                interactions={k: dict(n=len(v), mean=mean(v)) for k, v in interactions.items()})


def compare(pairs):
    """Use the same questions, repetitions and speakers for all baseline contrasts."""
    blocks = defaultdict(list)
    for row in pairs:
        blocks[row["probe"], row["iteration"]].append(row)
    matched = []
    coverage = []
    for (probe, iteration), rows in blocks.items():
        counts = Counter(r["topology"] for r in rows if r["delta"])
        complete = all(counts[name] == len(AGENTS) for name in TOPOLOGIES)
        coverage.append(dict(probe=probe, iteration=iteration, complete=complete,
                             paired={name: counts[name] for name in TOPOLOGIES}))
        if complete:
            matched.extend(rows)

    def groups(rows):
        return {name: _group([r for r in rows if r["topology"] == name]) for name in TOPOLOGIES}

    common = groups(matched)
    baseline = common["independent"]["changes"]
    for name, group in common.items():
        if name != "independent":
            group["delta_vs_independent"] = {
                k: group["changes"][k]["delta"] - baseline[k]["delta"] if matched else None for k in COMMON}
    return dict(planned=len(pairs), paired=sum(bool(p["delta"]) for p in pairs), blocks=coverage,
                complete_blocks=sum(b["complete"] for b in coverage),
                all_pairs=groups(pairs), matched=common)


def analyze_with_attempts(dataset, grades_dir, run=None):
    """Keep rejected attempts available for separate judge cost accounting."""
    jobs = judge.schedule(dataset)
    config = json.loads((grades_dir / "config.json").read_text(encoding="utf-8"))
    client = ModelClient(config["provider"], config["judge_model"], "")
    attempts = judge.load_attempts(grades_dir, judge.configuration(client, jobs))
    judge.completed_keys(jobs, attempts)
    grades = {(r["view"], r["sample_id"]): r["grades"] for r in attempts if "grades" in r}
    slots, blocks, manifest = _index(dataset, jobs)
    pairs = []
    for probe, iteration in blocks:
        for name in TOPOLOGIES:
            for agent in AGENTS:
                key = probe, iteration, name, agent
                pair = _pair(slots[key + (1,)], slots[key + (2,)], grades, jobs)
                if "communication_ablation" in manifest and pair["response_sample_id"]:
                    interaction = _visible(jobs, "interactions", pair["response_sample_id"])
                    pair["peer_target"] = interaction.get("source_node")
                pairs.append(pair)
    report = compare(pairs)
    if "communication_ablation" in manifest:
        if manifest["communication_ablation"] != topology_ablation.POLICY or "fixed_inputs_sha256" not in manifest:
            raise ValueError("Unknown ablation policy or missing fixed inputs")
        report["contrasts"] = topology_ablation.contrasts(pairs)
        visibility = report["contrasts"]["visibility"]
        if visibility["same_target"] != visibility["targets_compared"]:
            raise ValueError("Visibility comparison requires identical targets")
    report["judge"] = dict(config, attempts=len(attempts), valid=len(grades))
    report["turn_status"] = Counter(r["status"] for r in slots.values())
    report["missing_questions"] = [sid for (view, sid), (rule, _) in jobs.items() if rule.fixed_scores]
    if run:
        report["correction_reasons"] = _audit(
            run, manifest, {(r["transcript"], r["id"]): r for r in slots.values()})
    return report, pairs, attempts


def analyze(dataset, grades_dir, run=None):
    report, pairs, _ = analyze_with_attempts(dataset, grades_dir, run)
    return report, pairs


def configure(parser):
    parser.add_argument("--dataset", type=Path, required=True, help="Topology dataset with its private index")
    parser.add_argument("--judge", type=Path, required=True, help="Blind judge output directory")
    parser.add_argument("--run", type=Path, help="Original topology run for transcript and repair checks")
    parser.add_argument("--output", type=Path, help="New directory for summary.json and pairs.jsonl")
    parser.set_defaults(handler=main, parser=parser)


def main(args):
    try:
        report, pairs = analyze(args.dataset, args.judge, args.run)
        if args.output:
            args.output.mkdir(parents=True, exist_ok=False)
            write_json(args.output / "summary.json", report)
            with (args.output / "pairs.jsonl").open("w", encoding="utf-8") as stream:
                for pair in pairs:
                    print(json.dumps(pair, ensure_ascii=False), file=stream)
            report = dict(planned=report["planned"], paired=report["paired"],
                          complete_blocks=report["complete_blocks"],
                          matched={name: dict(n=group["paired"], delta={
                              k: stats["delta"] for k, stats in group["changes"].items()})
                              for name, group in report["matched"].items()})
        print(json.dumps(report, indent=2, ensure_ascii=False))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        args.parser.error(str(exc))
