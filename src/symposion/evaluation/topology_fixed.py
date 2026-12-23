"""Freeze paired pilot openings and their cited passages for controlled second rounds."""

import hashlib
import json
from dataclasses import asdict, replace
from pathlib import Path

from symposion.agent.actions import StructuredAnswer
from symposion.domain.turn import Turn
from symposion.domain.argument import Argument
from symposion.mas.transcript import matched_stages
from symposion.paths import ROOT

from .reports import write_json

POLICY = "first-complete-pair-in-schedule/opening-citations-v1"
BOUND_FIELDS = ("provider", "model", "profiles", "agents", "corpora", "argument_schema_version")


def _digest(data):
    raw = json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
    return hashlib.sha256(raw).hexdigest()


def _opening(data):
    answer = StructuredAnswer(**dict(data, argument=Argument.from_dict(data["argument"])))
    if answer.target_refs:
        raise ValueError("An opening cannot target another message")
    return answer


def freeze(run, directory):
    """Only inspect round one. A failed response must never disqualify an opening."""
    from .topology_dataset import _check_header, _load_corpora, validate_config

    config = json.loads((run / "config.json").read_text(encoding="utf-8"))
    cases = validate_config(config)
    if "fixed_inputs" in config:
        raise ValueError("Expected a pilot with autonomous retrieval")
    corpora = _load_corpora(config, directory)
    blocks, failures = {}, []
    for trial in config["schedule"]:
        name = trial["transcript"]
        if Path(name).name != name:
            raise ValueError("Expected a local transcript filename")
        probe, iteration = trial["probe"], trial["iteration"]
        block = blocks.setdefault((probe, iteration), dict(probe=probe, iteration=iteration, source=None))
        with (run / name).open(encoding="utf-8") as stream:
            rows = [json.loads(stream.readline()) for _ in config["agents"]]
        answers, evidence, errors = {}, {}, {}
        for agent, row in zip(config["agents"], rows, strict=True):
            _check_header(row, "opening", agent, cases[probe]["question"], trial["topology"], config)
            result = row["result"]
            data, error = result["answer"], result["error"]
            if (row["round_id"] != 1 or row["id"] != f"1-{agent}" or result["agent_id"] != agent
                    or row.get("inbox_ids") or result["metrics"].get("replayed")
                    or (data is None) == (error is None)):
                raise ValueError(f"Invalid opening in {name}")
            if error is not None:
                if not isinstance(error, str) or not error.strip():
                    raise ValueError(f"Invalid opening error in {name}")
                errors[agent] = error
                continue
            answer = _opening(data)
            answers[agent] = data
            evidence[agent] = [asdict(corpora[agent].read(pid)) for pid in answer.citations]
        if errors:
            failures.append(dict(transcript=name, errors=errors))
        elif not block["source"]:
            block.update(source=name, opening_sha256=_digest(rows), answers=answers, evidence=evidence,
                         source_usage={r["result"]["agent_id"]: r["result"]["metrics"] for r in rows})
    payload = dict(policy=POLICY, cases=config["cases"], repeat=config["repeat"],
                   blocks=list(blocks.values()), opening_failures=failures,
                   **{key: config[key] for key in BOUND_FIELDS})
    return dict(payload, sha256=_digest(payload))


def read_manifest(directory):
    data = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    check_digest(data)
    return data


def check_digest(data):
    if data["policy"] != POLICY or _digest({k: v for k, v in data.items() if k != "sha256"}) != data["sha256"]:
        raise ValueError("Fixed input manifest changed or unsupported")


def key(record):
    return record["probe"], record["iteration"]


def opening_sample_id(fingerprint, record):
    """One blind grade per shared author opening, independent of its four deliveries."""
    return _digest([fingerprint, *key(record), record["agent_id"]])[:24]


def prepare(config, corpora=None):
    """Check every scheduled block before the first paid request or offline audit."""
    if "fixed_inputs" not in config:
        return {}
    data = config["fixed_inputs"]
    check_digest(data)
    if (any(data[k] != config[k] for k in BOUND_FIELDS)
            or any(c not in data["cases"] for c in config["cases"])
            or config["repeat"] > data["repeat"]):
        raise ValueError("Fixed inputs do not match the requested pilot")
    blocks = {key(b): b for b in data["blocks"]}
    if len(blocks) != len(data["blocks"]):
        raise ValueError("Duplicate fixed block")
    selected = {}
    for trial in config["schedule"]:
        pair = key(trial)
        if pair in selected:
            continue
        block = blocks.get(pair)
        if not block or not block["source"]:
            raise ValueError(f"No complete opening pair for {pair}")
        for agent in config["agents"]:
            answer = _opening(block["answers"][agent])
            passages = block["evidence"][agent]
            if (tuple(p["id"] for p in passages) != answer.citations or
                    (corpora and passages != [asdict(corpora[agent].read(pid)) for pid in answer.citations])):
                raise ValueError(f"Fixed evidence differs from the corpus for {agent}")
        selected[pair] = block
    return selected


def bind(participants, question, block):
    """Each topology gets a fresh private turn for each speaker."""
    return [replace(p, fixed_opening=Turn(question, _opening(block["answers"][p.profile.agent_id])))
            for p in participants]


def check_rows(rows, block, agents):
    """Check both restored answers and actual second-round evidence on resume and analysis."""
    if not block:
        if any(r.get("fixed_opening_sha256") or r.get("result", {}).get("metrics", {}).get("replayed")
               for r in rows):
            raise ValueError("Replayed opening in autonomous trial")
        return
    if len(rows) < len(agents):
        raise ValueError("Missing fixed openings")
    topology = rows[0]["topology"]
    expected = matched_stages(rows, topology, agents)
    if len(rows) != len(expected):
        raise ValueError("Incomplete fixed trial")
    for i, row in enumerate(rows):
        stage, speaker = expected[i]
        if row["stage"] != stage or row["topology"] != topology:
            raise ValueError("Unexpected fixed trial stage")
        if row.get("fixed_opening_sha256") != block["opening_sha256"]:
            raise ValueError("Fixed opening fingerprint mismatch")
        if speaker == "chair":
            continue
        result = row["result"]
        metrics, answer, agent = result["metrics"], result["answer"], result["agent_id"]
        if agent != speaker or (answer is None) == (result["error"] is None):
            raise ValueError("Unexpected fixed trial result")
        if i < len(agents):
            if (row["round_id"] != 1
                    or _digest(answer) != _digest(block["answers"][agent]) or result["error"] is not None
                    or metrics.get("replayed") is not True or metrics["actions"]
                    or any(metrics[k] != 0 for k in ("llm_calls", "input_tokens", "output_tokens",
                                                     "correction_count", "request_errors"))):
                raise ValueError("Fixed opening differs from the selected pair")
        else:
            ids = block["answers"][agent]["citations"]
            if (row["round_id"] != 2 or metrics.get("fixed_passage_ids") != ids
                    or metrics["actions"] not in ([], ["answer"])):
                raise ValueError("Unexpected retrieval or changed second-round evidence")
            if answer:
                Argument.from_dict(answer["argument"]).validate_citations(ids)


def describe(data):
    return dict(policy=data["policy"], sha256=data["sha256"],
                failed_opening_pairs=len(data["opening_failures"]),
                blocks=[dict(probe=b["probe"], iteration=b["iteration"], source=b["source"],
                             passages={a: v["citations"] for a, v in b.get("answers", {}).items()})
                        for b in data["blocks"]])


def configure(parser):
    parser.add_argument("--run", required=True, type=Path, help="Autonomous topology pilot directory")
    parser.add_argument("--directory", type=Path, default=ROOT / "data/processed/classics")
    parser.add_argument("--output", required=True, type=Path, help="New directory for the fixed input manifest")
    parser.set_defaults(handler=main, parser=parser)


def main(args):
    try:
        data = freeze(args.run, args.directory)
        args.output.mkdir(exist_ok=False, parents=True)
        write_json(args.output / "manifest.json", data)
        print(json.dumps(describe(data), indent=2))
    except (OSError, KeyError, TypeError, ValueError) as exc:
        args.parser.error(str(exc))
