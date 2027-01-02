"""Generate an offline dialogue audit for public pilot histories or one CLI transcript."""

import json
from pathlib import Path

from ..shared.digest import json_digest
from ..shared.reports import write_json
from .dataset import access_from_input, load_dataset
from .metrics import measure, summarize
from .transcript import audit_transcript


def run(*, dataset=None, transcript=None, output=None):
    if (dataset is None) == (transcript is None):
        raise ValueError("Choose a dataset or one debate transcript")
    if dataset is not None:
        manifest, inputs, _ = load_dataset(dataset)
        histories = [measure(access_from_input(row)) for row in inputs]
        groups = {"fixed": "S", "target_controls": "C"}
        by_set = {name: summarize([h for h in histories if h["id"].startswith(prefix)])
                  for name, prefix in groups.items()}
        if sum(s["histories"] for s in by_set.values()) != len(inputs):
            raise ValueError("Unrecognized dialogue pilot history")
        report = dict(source="synthetic_prefixes", dataset_digest=manifest["dataset_digest"],
                      by_set=by_set, execution=None)
    else:
        rows = [json.loads(line) for line in transcript.read_text(encoding="utf-8").splitlines() if line.strip()]
        history = audit_transcript(rows)
        histories = [history]
        report = dict(source="transcript", transcript_digest=json_digest(rows),
                      dialogue=summarize(histories), execution=history["execution"])
    if output is not None:
        output.mkdir(parents=True, exist_ok=False)
        with (output / "per_history.jsonl").open("x", encoding="utf-8") as stream:
            for history in histories:
                print(json.dumps(history, ensure_ascii=False), file=stream)
        write_json(output / "summary.json", report)
    return report


def configure(parser):
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--dataset", type=Path, help="Audit the committed prefixes from dialogue-dataset")
    source.add_argument("--transcript", type=Path, help="Audit a structured two-speaker debate JSONL")
    parser.add_argument("--output", type=Path, help="New folder for the summary and per-history audit")


def main(args):
    try:
        report = run(dataset=args.dataset, transcript=args.transcript, output=args.output)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        args.parser.error(f"Cannot audit dialogue input: {exc}")
    print(json.dumps(report, ensure_ascii=False, indent=2))
