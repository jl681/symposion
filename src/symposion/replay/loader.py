"""Join validated trial costs, optional grades and recorded turns for replay."""

import json
from pathlib import Path

from symposion.evaluation.topology import costs, quality
from symposion.evaluation.topology.fixed import key

BATCHES = (
    ("topology-budget-01", "budget-dataset-01", "budget-judge-01", "同预算复测"),
    ("topology-ablation-01", "ablation-dataset-01", "ablation-judge-01", "通信消融"),
    ("topology-01", "topology-dataset-02", "topology-judge-02", "同轮次基线"),
)


def load_batches(root: Path, *, run: Path | None = None, dataset: Path | None = None,
                 judge: Path | None = None) -> list[dict]:
    """Select one explicit run or the available default experiments in display order."""
    if bool(dataset) != bool(judge) or (dataset and not run):
        raise ValueError("Use --dataset and --judge together with --run")
    if run:
        return [load_batch(run, dataset, judge, run.name)]

    batches = []
    for name, dataset_name, judge_name, title in BATCHES:
        if not (root / name / "summary.json").exists():
            continue
        dataset, judge = root / dataset_name, root / judge_name
        if not (dataset / "manifest.json").exists() or not (judge / "results.json").exists():
            dataset = judge = None
        batches.append(load_batch(root / name, dataset, judge, title))
    if not batches:
        raise ValueError("No recorded experiments found. Supply --run with a completed topology run.")
    return batches


def _load_grades(dataset, judge, run):
    report, pairs, attempts = quality.analyze_with_attempts(dataset, judge, run)
    scores = {}
    for attempt in attempts:
        if "grades" in attempt:
            scores.setdefault(attempt["sample_id"], {}).update(attempt["grades"])

    grades = {}
    for pair in pairs:
        for number, field in enumerate(("opening_sample_id", "response_sample_id"), 1):
            grades[pair["transcript"], number, pair["agent_id"]] = scores.get(pair[field], {})
    return report["judge"]["judge_model"], grades


def _load_rows(run, trial, openings, grades):
    name = trial["transcript"]
    rows = [json.loads(line) for line in (run / name).read_text(encoding="utf-8").splitlines()]
    # Keep the cost of reused work visible without adding it to new tokens.
    for row in rows:
        if "chair" in row:
            if row["chair"]["metrics"].get("replayed"):
                path = run / f'{trial["probe"]}-{trial["iteration"]}-assignment.json'
                row["source_metrics"] = json.loads(path.read_text(encoding="utf-8"))["chair"]["metrics"]
            continue
        agent = row["result"]["agent_id"]
        row["grades"] = grades.get((name, row["round_id"], agent), {})
        if row["round_id"] == 1 and key(trial) in openings:
            row["source_metrics"] = openings[key(trial)][agent]
    return rows


def load_batch(run: Path, dataset: Path | None, judge: Path | None, title: str) -> dict:
    config = json.loads((run / "config.json").read_text(encoding="utf-8"))
    _, trials = costs.analyze(run)
    openings = {key(b): b["source_usage"] for b in config.get("fixed_inputs", {}).get("blocks", [])
                if b.get("source")}
    judge_model, grades = _load_grades(dataset, judge, run) if dataset and judge else (None, {})
    debates = []
    for trial in trials:
        rows = _load_rows(run, trial, openings, grades)
        debates.append(dict(name=trial["transcript"], probe=trial["probe"], iteration=trial["iteration"],
                            topology=trial["topology"], rows=rows, completed=trial["completed"],
                            stop=trial.get("budget_stop"), new_tokens=trial["total"]["tokens"]))
    return dict(title=title, name=run.name, model=config["model"], judge=judge_model,
                limit=config.get("token_budget"), debates=debates)
