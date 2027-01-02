"""Freeze public dialogue prefixes, separate reference labels and a future trial schedule."""

import json
from dataclasses import asdict
from pathlib import Path

from symposion.domain.argument import ARGUMENT_SCHEMA_VERSION
from symposion.mas.communication.messages import MessageKind, decode_message, validate_questions, validate_target_refs
from symposion.mas.config import DEFAULT_AGENTS
from symposion.mas.deliberation.acts import allowed_dialogue_acts
from symposion.mas.deliberation.targets import target_candidates
from symposion.mas.memory.discussion import discussion_state
from symposion.mas.memory.ownership import MemoryAccess
from symposion.paths import PACKAGE

from ..shared.digest import json_digest
from ..shared.reports import write_json
from .controls import target_controls
from .scenarios import Scenario, fixed_scenarios


TOPICS = PACKAGE / "data/topology_pilot.json"
POLICIES = {
    "A": dict(target="previous", response="cited"),
    "B": dict(target="selected", response="cited"),
    "C": dict(target="selected", response="act_aware"),
}
FIXED_CASES = {
    "S01": "direct_question", "S02": "ambiguous_question", "S03": "missing_evidence",
    "S04": "unanswered_earlier_question", "S05": "repeated_question", "S06": "sufficient_answer",
    "S07": "partial_answer", "S08": "reopened_disagreement",
}


def _opening_plan():
    """Schedule each arm order once. All arms in one block require the same frozen openings."""
    topics = json.loads(TOPICS.read_text(encoding="utf-8"))
    if ([t["id"] for t in topics] != ["T01", "T02", "T03"]
            or len({t["question"] for t in topics if t["question"].strip()}) != 3):
        raise ValueError("Expected three distinct debate topics")
    blocks = []
    for i, (topic, order) in enumerate(zip(topics, ("ABC", "BCA", "CAB"), strict=True), 1):
        # Reverse within a topic so each policy precedes each other policy once.
        for repeat, sequence in enumerate((order, order[::-1]), 1):
            key = f"D{i:02}-{repeat}"
            blocks.append(dict(opening_id=key, source_topic=topic["id"], category=topic["category"],
                               question=topic["question"], repeat=repeat, status="pending",
                               trials=[dict(id=f"{key}-{p}", policy=p) for p in sequence]))
    return blocks


def access_from_input(row: dict) -> MemoryAccess:
    """Restore only public history, without reading any reference or arm assignment."""
    if (set(row) != {"id", "question", "reader", "next_round", "messages"}
            or row["reader"] not in DEFAULT_AGENTS
            or not isinstance(row["question"], str) or not row["question"].strip()):
        raise ValueError("Invalid public dialogue input")
    messages = tuple(decode_message(item) for item in row["messages"])
    access = MemoryAccess("evaluation", row["id"], DEFAULT_AGENTS, "decentralized",
                          row["next_round"], messages, explicit_targets=True)
    expected = {(n, actor) for n in range(1, access.next_round) for actor in DEFAULT_AGENTS}
    if not expected or len(expected) != len(messages) or expected != {(m.round_id, m.sender_id) for m in messages}:
        raise ValueError("Expected one publication per speaker per completed round")
    for m in messages:
        kind = MessageKind.OPENING if m.round_id == 1 else MessageKind.RESPONSE
        if (m.kind != kind or m.argument is None or m.id != f"{m.round_id}-{m.sender_id}"
                or set(m.recipient_ids) != set(DEFAULT_AGENTS) - {m.sender_id}):
            raise ValueError("Expected a structured two-speaker dialogue")
        validate_questions(m.argument, m.recipient_ids, required=True)
    return access


def _rows(case: Scenario):
    row = dict(id=case.id, question=case.question, reader=case.reader,
               next_round=1 + max(m.round_id for m in case.messages),
               messages=[asdict(m) for m in case.messages])
    access = access_from_input(row)
    candidates = target_candidates(access, case.reader)
    if case.focus.message_id not in {c.message_id for c in candidates}:
        raise ValueError(f"Ineligible reference message in {case.id}")
    target = next(m for m in access.inbox(case.reader) if m.id == case.focus.message_id)
    validate_target_refs((case.focus.ref_id,), target, reader_id=case.reader)
    state = discussion_state(access, case.reader)
    legal = allowed_dialogue_acts(target.argument, case.focus.ref_id,
                                  can_accept=state.original_question(target, case.reader) is not None)
    if not case.criterion.strip() or not set(case.acts) <= set(legal):
        raise ValueError(f"Invalid dialogue expectation in {case.id}")
    label = dict(id=case.id, focus=asdict(case.focus), previous=candidates[-1].message_id,
                 criterion=case.criterion)
    if case.probe:
        progress = state.question_progress(case.focus.message_id, case.focus.ref_id)
        previous = case.focus.message_id == label["previous"]
        expected_status = "unanswered"
        if case.variant == "pilot":
            expected_status = "responded" if case.probe == "T05" else "answered"
        if previous != (case.variant == "recent") or progress["status"] != expected_status:
            raise ValueError(f"Incorrect recency or question status in {case.id}")
        label.update(probe=case.probe, variant=case.variant, question_status=progress["status"],
                     score_scope="message")
    else:
        if not case.acts:
            raise ValueError(f"Missing reference acts for {case.id}")
        label.update(scenario=FIXED_CASES[case.id], preferred_acts=list(case.acts), score_scope="focus")
    return row, label


def build_dataset():
    """Produce a deterministic experiment plan and two independently consumable tables."""
    fixed = tuple(fixed_scenarios())
    controls = tuple(target_controls())
    cases = fixed + controls
    if (tuple(s.id for s in fixed) != tuple(FIXED_CASES) or len({s.id for s in cases}) != len(cases)
            or len({(s.probe, s.variant) for s in controls}) != 12):
        raise ValueError("Missing or duplicate dialogue scenarios")
    inputs, labels = [], []
    for case in cases:
        row, label = _rows(case)
        inputs.append(row)
        labels.append(label)
    presentations = []
    orders = ("chronological", "reversed")
    for i, case in enumerate(controls):
        # Rotate the starting order within and across the four-history blocks.
        for order in (orders if (i + i // 4) % 2 == 0 else orders[::-1]):
            presentations.append(dict(trial_id=f"{case.id}-{order}", id=case.id, order=order))
    blocks = _opening_plan()
    summary = dict(opening_pairs_planned=len(blocks), debates_planned=sum(len(b["trials"]) for b in blocks),
                   fixed_scenarios=len(fixed), target_probes=len({s.probe for s in controls}),
                   target_histories=len(controls), target_presentations_planned=len(presentations),
                   generated_debates=0, model_calls=0)
    manifest = dict(dataset="dialogue_pilot", version=1, argument_schema=ARGUMENT_SCHEMA_VERSION,
                    summary=summary, synthetic_inputs=True, agents=list(DEFAULT_AGENTS),
                    debate_settings=dict(topology="decentralized", rounds=3, memory="full",
                                         structured_arguments=True, peer_understanding=True, dialogue_acts=True,
                                         belief_revision=True, question_addressing=True, discussion_state=True,
                                         dynamic_termination=False, provider="deepseek", model="deepseek-flash",
                                         judge_model="deepseek-v4-pro"),
                    policies=POLICIES, opening_blocks=blocks, target_presentations=presentations,
                    inputs_digest=json_digest(inputs), references_digest=json_digest(labels))
    manifest["dataset_digest"] = json_digest(manifest)
    return manifest, inputs, labels


def load_dataset(directory: Path):
    """Verify the ordered tables and the plan before pairing any public input with a label."""
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    plan = {key: value for key, value in manifest.items() if key != "dataset_digest"}
    if (plan.get("dataset") != "dialogue_pilot" or plan.get("version") != 1
            or plan.get("argument_schema") != ARGUMENT_SCHEMA_VERSION
            or json_digest(plan) != manifest.get("dataset_digest")):
        raise ValueError("Invalid dialogue dataset manifest")
    tables = []
    for name in ("inputs", "references"):
        path = directory / f"{name}.jsonl"
        rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
        if json_digest(rows) != plan.get(f"{name}_digest"):
            raise ValueError(f"Dialogue dataset {name} digest mismatch")
        tables.append(rows)
    inputs, labels = tables
    if [row["id"] for row in inputs] != [label["id"] for label in labels]:
        raise ValueError("Dialogue input and reference IDs disagree")
    return manifest, inputs, labels


def run(output=None):
    manifest, inputs, labels = build_dataset()
    if output is not None:
        output.mkdir(parents=True, exist_ok=False)
        for name, rows in (("inputs", inputs), ("references", labels)):
            with (output / f"{name}.jsonl").open("x", encoding="utf-8") as stream:
                for row in rows:
                    print(json.dumps(row, ensure_ascii=False), file=stream)
        write_json(output / "manifest.json", manifest)
    return dict(**manifest["summary"], dataset_digest=manifest["dataset_digest"])


def configure(parser):
    parser.add_argument("--output", type=Path, help="New folder for the manifest, inputs and references")


def main(args):
    try:
        report = run(args.output)
    except (OSError, ValueError) as exc:
        args.parser.error(str(exc))
    print(json.dumps(report, indent=2))
