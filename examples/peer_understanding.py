"""Compare two readings differing in one assumption, or replay an actual opening."""

import argparse
import json
from dataclasses import asdict
from pathlib import Path

from symposion.domain.argument import Argument, ArgumentNode, Inference
from symposion.mas.communication.messages import DebateMessage, MessageKind
from symposion.mas.deliberation.understanding import read_peer
from symposion.models.client import ModelClient, add_model_options


def cases():
    question = "持续的痛苦是否排除幸福？请注意达到快乐上限与幸福之间的条件关系。"
    for label, condition in (
        ("A", "达到快乐上限是幸福的必要条件。"),
        ("B", "达到快乐上限是幸福的充分条件，但不是必要条件。"),
    ):
        graph = Argument((
            ArgumentNode("t1", "thesis", "interpretation", "持续的痛苦排除幸福。"),
            ArgumentNode("p1", "premise", "interpretation", "持续的痛苦意味着快乐没有达到上限。",
                         ("epicurus_princdoc_s3",)),
            ArgumentNode("a1", "assumption", "interpretation", condition),
        ), (Inference("i1", ("p1", "a1"), "t1", "从未达到快乐上限推出不幸福。"),))
        yield label, question, DebateMessage(
            "1-epicurus", 1, "epicurus", ("epictetus",), "opening", graph.render(),
            passage_ids=graph.passage_ids, argument=graph)


def replay(path):
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            row = json.loads(line)
            if (row.get("message") or {}).get("id") == "1-epictetus":
                target = DebateMessage(**row["message"])
                if target.kind is MessageKind.OPENING and target.sender_id == "epictetus":
                    yield target.id, row["question"], target
                    return
    raise ValueError("Missing Epictetus opening")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--trace", action="store_true")
    parser.add_argument("--live", action="store_true", required=True, help="Send the selected inputs to the model API")
    parser.add_argument("--replay", type=Path)
    add_model_options(parser)
    args = parser.parse_args()
    client = ModelClient.configure(args.provider, args.model, live=True)
    for label, question, target in replay(args.replay) if args.replay else cases():
        print(label, target.body, sep="\n")
        try:
            result = read_peer(client, target.recipient_ids[0], question, target, trace=args.trace)
        except (ValueError, OSError) as exc:
            parser.error(f"{label}: {exc}")
        print(json.dumps(asdict(result), ensure_ascii=False, indent=2))
