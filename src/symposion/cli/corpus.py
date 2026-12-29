"""Search and read corpus passages."""

import json
from dataclasses import asdict
from pathlib import Path

from symposion.knowledge.corpus import Corpus
from symposion.paths import DATA


def configure(parser):
    parser.add_argument("--directory", type=Path, default=DATA)
    if parser.command == "search":
        parser.add_argument("query")
        parser.add_argument("--top-k", type=int, default=5)
    else:
        parser.add_argument("passage_id")


def main(args):
    parser = args.parser
    if args.command == "search" and args.top_k < 1:
        parser.error("--top-k must be positive")
    corpus = Corpus(args.directory)
    if args.command == "search":
        output = [asdict(hit) for hit in corpus.search(args.query, args.top_k)]
    else:
        try:
            output = asdict(corpus.read(args.passage_id))
        except KeyError:
            parser.error(f"Unknown passage: {args.passage_id}")
    print(json.dumps(output, ensure_ascii=False, indent=2))
