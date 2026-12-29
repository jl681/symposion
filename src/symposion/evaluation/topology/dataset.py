"""Build blinded contribution and interaction samples from a matched topology run."""

import hashlib
import json
from collections import Counter
from dataclasses import asdict
from pathlib import Path
from tempfile import TemporaryDirectory

from symposion.domain.argument import ARGUMENT_SCHEMA_VERSION, Argument
from symposion.knowledge.corpus import Corpus
from symposion.mas.communication.messages import (
    CHALLENGES, Assignment, AssignmentMessage, DebateMessage, MessageKind, validate_target_refs,
)
from symposion.paths import ROOT

from ..shared.reports import write_json
from . import ablation, fixed as fixed_inputs
from .pilot import PROFILES, corpus_hashes, schedule


def transcript_digests(name, raw):
    """Check the file contents and distinguish byte-identical trials by filename."""
    return hashlib.sha256(raw).hexdigest(), hashlib.sha256(name.encode() + raw).hexdigest()


def trial_sample_id(digest, local_id):
    """Identify a single contribution unless the opening is shared across trials."""
    return hashlib.sha256(f"{digest}/{local_id}".encode()).hexdigest()[:24]


def _load_corpora(config, directory):
    corpora = {}
    for profile in PROFILES:
        key = profile.agent_id
        path = directory / key
        if config["corpora"][key] != corpus_hashes(path):
            raise ValueError(f"Corpus differs from pilot for {key}")
        corpus = Corpus(path)
        if corpus.authors != {profile.corpus_author or profile.name}:
            raise ValueError(f"Unexpected corpus author for {key}")
        corpora[key] = corpus
    return corpora


def _assignments(row, openings, topology):
    """Check each excerpt against the other speaker's published opening."""
    tasks = {}
    ids = {}
    for data in row["chair"]["assignments"]:
        task = Assignment(**data)
        peer = openings[task.source_message]
        message = AssignmentMessage.from_opening(peer, task.recipient, task.source_node, task.challenge)
        if task != message.payload or task.recipient in tasks:
            raise ValueError("Duplicate assignment or mismatched excerpt")
        tasks[task.recipient] = task
        ids[task.recipient] = message.id
    if set(tasks) != {m.sender_id for m in openings.values()}:
        raise ValueError("Expected one assignment per speaker")
    if topology == "hybrid" and row["assignment_ids"] != ids:
        raise ValueError("Invalid assignment IDs")
    return tasks


def _interaction(sample, own, peer, task, refs, topology, *, controlled=False):
    """Only project information available to this author at the round boundary."""
    data = dict(sample, own_opening=own["argument"])
    if topology == "independent":
        if refs:
            raise ValueError("Self-critique cannot target a peer")
        return data
    if topology == "decentralized":
        validate_target_refs(refs, peer)
        if controlled:
            data.update(challenge=CHALLENGES["scope"], source_node=refs[0])
    else:
        data["challenge"] = CHALLENGES[task.challenge]
        data["source_node"] = task.source_node
        if topology == "centralized":
            if refs != ([task.source_node] if controlled else []):
                raise ValueError("Invalid excerpt-only target")
            return dict(data, peer_excerpt=task.excerpt)
        if refs != [task.source_node]:
            raise ValueError("Response missed the assigned node")
    return dict(data, peer_argument=asdict(peer.argument), target_refs=refs)


def _check_header(row, stage, agent, question, topology, config):
    metrics = row["chair" if agent == "chair" else "result"]["metrics"]
    if (row["question"] != question or row["topology"] != topology
            or row["matched_rounds"] is not True or row["live"] is not True
            or row["provider"] != config["provider"] or metrics["model"] != config["model"]
            or row["argument_schema_version"] != ARGUMENT_SCHEMA_VERSION
            or row["stage"] != stage or metrics["stage"] != stage or metrics["agent_id"] != agent):
        raise ValueError(f"Unexpected transcript metadata for {stage} by {agent}")


def _check_delivery(row, topology, peer, graph):
    agent = row["result"]["agent_id"]
    peer_id = f"1-{peer}"
    opening = row["round_id"] == 1
    if topology == "centralized":
        if row.get("inbox_ids") or row.get("target_message_id"):
            raise ValueError("Unexpected direct delivery for an excerpt-only response")
        return  # The assignment is the complete delivery record in this format.
    expected = []
    if not opening and topology != "independent":
        expected.append(peer_id)
        if topology == "hybrid":
            expected.append(f"1-chair-{agent}")
            if row["target_message_id"] != peer_id:
                raise ValueError("Unexpected peer target")
    if row["inbox_ids"] != sorted(expected):
        raise ValueError("Unexpected inbox")
    if topology == "decentralized" and graph:
        msg = DebateMessage(**row["message"])
        answer = row["result"]["answer"]
        if (msg.id != row["id"] or msg.sender_id != agent or msg.kind != row["stage"]
                or msg.round_id != row["round_id"] or msg.argument != graph
                or msg.recipient_ids != (peer,)
                or msg.target_message_id != (None if opening else peer_id)
                or list(msg.target_refs) != answer["target_refs"]):
            raise ValueError("Published message differs from contribution")
        return msg


def _trial_samples(rows, trial, config, case, corpora, digest):
    """Yield an audit record for every scheduled turn, including blocked replies."""
    topology = trial["topology"]
    question = case["question"]
    agents = config["agents"]
    chaired = topology in ("centralized", "hybrid")
    second = {"independent": "self_critique", "decentralized": "objection"}.get(topology, "response")
    own_samples = {}
    messages = {}
    tasks = {}
    blocked = None
    cursor = 0
    for number, stage in enumerate(("opening", second), 1):
        if number == 2 and chaired and not blocked:
            row = rows[cursor]
            cursor += 1
            _check_header(row, "assignment", "chair", question, topology, config)
            if row["chair"]["error"]:
                blocked = row["chair"]["error"]
            else:
                tasks = _assignments(row, messages, topology)
        for agent in agents:
            local_id = f"{number}-{agent}"
            peer = next(key for key in agents if key != agent)
            record = dict(trial, category=case["category"], agent_id=agent, round_id=number,
                          stage=stage, id=local_id, sample_id=None)
            if number == 2 and blocked:
                yield dict(record, status="not_started", error=blocked), None, None
                continue

            row = rows[cursor]
            cursor += 1
            _check_header(row, stage, agent, question, topology, config)
            result = row["result"]
            if row["id"] != local_id or row["round_id"] != number or result["agent_id"] != agent:
                raise ValueError(f"Expected contribution {local_id}")
            answer = result["answer"]
            error = result["error"]
            if error is not None and (not isinstance(error, str) or not error.strip()):
                raise ValueError(f"Invalid error for {local_id}")
            if (answer is None) == (error is None):
                raise ValueError(f"Expected an answer or error for {local_id}")
            graph = Argument.from_dict(answer["argument"]) if answer is not None else None
            message = _check_delivery(row, topology, peer, graph)
            record.update(line=cursor, correction_count=result["metrics"]["correction_count"])
            if graph is None:
                if number == 1:
                    blocked = "Incomplete opening round"
                yield dict(record, status="failed", error=result["error"]), None, None
                continue

            refs = answer["target_refs"]
            if (not isinstance(refs, list) or (number == 1 and refs)
                    or list(graph.passage_ids) != answer["citations"]):
                raise ValueError(f"Invalid references for {local_id}")
            evidence = [asdict(corpora[agent].read(key)) for key in graph.passage_ids]
            sample_id = trial_sample_id(digest, local_id)
            if number == 1 and "fixed_inputs" in config:
                sample_id = fixed_inputs.opening_sample_id(config["fixed_inputs"]["sha256"], record)
            sample = dict(sample_id=sample_id, question=question, argument=asdict(graph), evidence=evidence)
            interaction = None
            if number == 1:
                own_samples[agent] = sample
                if chaired:
                    recipients = ("chair", peer) if topology == "hybrid" else ("chair",)
                    message = DebateMessage(local_id, 1, agent, recipients, MessageKind.OPENING,
                                            graph.render(), passage_ids=graph.passage_ids, argument=graph)
                if message:
                    messages[local_id] = message
            else:
                interaction = _interaction(sample, own_samples[agent], messages.get(f"1-{peer}"),
                                           tasks.get(agent), refs, topology,
                                           controlled="communication_ablation" in config)
                record["opening_sample_id"] = own_samples[agent]["sample_id"]
            yield dict(record, status="available", sample_id=sample_id), sample, interaction
    if cursor != len(rows):
        raise ValueError("Unexpected extra rows")


def validate_config(config):
    if (config["dataset"] != "topology_pilot" or config["matched_rounds"] is not True
            or config["argument_schema_version"] != ARGUMENT_SCHEMA_VERSION
            or config["agents"] != [profile.agent_id for profile in PROFILES]):
        raise ValueError("Expected a matched two-speaker topology pilot")
    cases = {c["id"]: c for c in config["cases"]}
    if (not cases or len(cases) != len(config["cases"]) or config["repeat"] < 1
            or config["schedule"] != list(schedule(config["cases"], config["repeat"]))
            or config["trials"] != len(config["schedule"])):
        raise ValueError("Invalid pilot schedule")
    return cases


def build_dataset(run, directory, output):
    if output.exists():
        raise ValueError("Choose a new output directory")
    config = json.loads((run / "config.json").read_text(encoding="utf-8"))
    cases = validate_config(config)
    corpora = _load_corpora(config, directory)
    blocks = fixed_inputs.prepare(config, corpora)
    ablation.prepare(config, blocks)
    index, contributions, interactions = [], {}, []
    hashes = {}
    for trial in config["schedule"]:
        name = trial["transcript"]
        if Path(name).name != name:
            raise ValueError("Expected a local transcript filename")
        raw = (run / name).read_bytes()
        hashes[name], digest = transcript_digests(name, raw)
        try:
            rows = [json.loads(line) for line in raw.splitlines()]
            fixed_inputs.check_rows(rows, blocks.get(fixed_inputs.key(trial)), config["agents"])
            ablation.check(run, config, trial, blocks.get(fixed_inputs.key(trial)), rows)
            for record, sample, interaction in _trial_samples(
                    rows, trial, config, cases[trial["probe"]], corpora, digest):
                index.append(record)
                if sample and contributions.setdefault(sample["sample_id"], sample) != sample:
                    raise ValueError("Inconsistent shared opening")
                if interaction:
                    interactions.append(interaction)
        except (IndexError, KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"{name}: invalid or incomplete transcript ({exc})") from exc

    counts = dict(planned_turns=len(index), contributions=len(contributions),
                  interactions=len(interactions), status=Counter(r["status"] for r in index))
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as temp:
        folder = Path(temp)
        for name, records in (("contributions", list(contributions.values())), ("interactions", interactions), ("index", index)):
            if name != "index":
                records.sort(key=lambda r: r["sample_id"])
            with (folder / f"{name}.jsonl").open("w", encoding="utf-8") as stream:
                for row in records:
                    print(json.dumps(row, ensure_ascii=False), file=stream)
        manifest = dict(version=1, counts=counts, corpora=config["corpora"],
                        transcripts=hashes, model=config["model"], provider=config["provider"])
        if blocks:
            manifest["fixed_inputs_sha256"] = config["fixed_inputs"]["sha256"]
        if "communication_ablation" in config:
            manifest["communication_ablation"] = config["communication_ablation"]
        write_json(folder / "manifest.json", manifest)
        folder.rename(output)
    return counts


def configure(parser):
    parser.add_argument("--run", required=True, type=Path, help="Topology pilot output directory")
    parser.add_argument("--directory", type=Path, default=ROOT / "data/processed/classics")
    parser.add_argument("--output", required=True, type=Path, help="New dataset directory")
    parser.set_defaults(handler=main, parser=parser)


def main(args):
    try:
        counts = build_dataset(args.run, args.directory, args.output)
        print(json.dumps(counts, indent=2))
    except (OSError, KeyError, TypeError, ValueError) as exc:
        args.parser.error(str(exc))
