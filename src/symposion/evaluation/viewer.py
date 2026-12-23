"""Build an offline, interactive replay of recorded topology experiments."""

import json
from pathlib import Path

from symposion.paths import ROOT
from . import topology_costs, topology_quality
from .topology_fixed import key

BATCHES = (
    ("topology-budget-01", "budget-dataset-01", "budget-judge-01", "同预算复测"),
    ("topology-ablation-01", "ablation-dataset-01", "ablation-judge-01", "通信消融"),
    ("topology-01", "topology-dataset-02", "topology-judge-02", "同轮次基线"),
)


def load_batch(run, dataset, judge, title):
    config = json.loads((run / "config.json").read_text(encoding="utf-8"))
    _, trials = topology_costs.analyze(run)
    openings = {key(b): b["source_usage"] for b in config.get("fixed_inputs", {}).get("blocks", [])
                if b.get("source")}
    grades = {}
    judge_model = None
    if dataset and judge:
        report, pairs, attempts = topology_quality.analyze_with_attempts(dataset, judge, run)
        judge_model = report["judge"]["judge_model"]
        scores = {}
        for attempt in attempts:
            if "grades" in attempt:
                scores.setdefault(attempt["sample_id"], {}).update(attempt["grades"])
        for pair in pairs:
            for number, field in enumerate(("opening_sample_id", "response_sample_id"), 1):
                grades[pair["transcript"], number, pair["agent_id"]] = scores.get(pair[field], {})

    debates = []
    for trial in trials:
        name = trial["transcript"]
        rows = [json.loads(line) for line in (run / name).read_text(encoding="utf-8").splitlines()]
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
        debates.append(dict(name=name, probe=trial["probe"], iteration=trial["iteration"],
                            topology=trial["topology"], rows=rows, completed=trial["completed"],
                            stop=trial.get("budget_stop"), new_tokens=trial["total"]["tokens"]))
    return dict(title=title, name=run.name, model=config["model"], judge=judge_model,
                limit=config.get("token_budget"), debates=debates)


def configure(parser):
    parser.add_argument("--run", type=Path, help="One completed topology run")
    parser.add_argument("--dataset", type=Path)
    parser.add_argument("--judge", type=Path)
    parser.add_argument("--output", type=Path, default=ROOT / "runs/symposion.html")


def main(args):
    if bool(args.dataset) != bool(args.judge) or (args.dataset and not args.run):
        args.parser.error("Use --dataset and --judge together with --run")
    try:
        if args.run:
            batches = [load_batch(args.run, args.dataset, args.judge, args.run.name)]
        else:
            root = ROOT / "runs"
            batches = []
            for run, dataset, judge, title in BATCHES:
                if not (root / run / "summary.json").exists():
                    continue
                graded = (root / dataset / "manifest.json").exists() and (root / judge / "results.json").exists()
                batches.append(load_batch(root / run, root / dataset if graded else None,
                                          root / judge if graded else None, title))
        if not batches:
            raise ValueError("No recorded experiments found. Supply --run with a completed topology run.")
        if args.output.suffix.lower() != ".html":
            raise ValueError("Expected an HTML output path")
        template = Path(__file__).with_suffix(".html").read_text(encoding="utf-8")
        data = json.dumps(batches, ensure_ascii=False).replace("<", "\\u003c")
        args.output.parent.mkdir(exist_ok=True, parents=True)
        args.output.write_text(template.replace("/*DATA*/", data), encoding="utf-8")
        print(args.output.resolve().as_uri())
    except (OSError, ValueError, KeyError, TypeError) as exc:
        args.parser.error(str(exc))
