"""Evaluate BM25 against the Mill pilot pool"""

import json
from pathlib import Path
from statistics import mean

from symposion.paths import ROOT

from ..shared.metrics import score
from .dataset import REVIEW, load, read_reviews


def evaluate(retriever, queries, labels, cutoffs):
    rows = []
    for qid, judgments in labels.items():
        ids = [hit.id for hit in retriever.search(queries[qid]["text"], max(cutoffs))]
        for k in cutoffs:
            rows.append(dict(query_id=qid, k=k, ranked=ids[:k],
                             missed=[p for p, g in judgments.items() if g and p not in ids[:k]],
                             unjudged=[p for p in ids[:k] if p not in judgments],
                             metrics=score(ids, judgments, k)))
    summary = {}
    for k in cutoffs:
        group = [row["metrics"] for row in rows if row["k"] == k]
        summary[k] = {}
        for name in group[0]:
            values = [m[name] for m in group if m[name] is not None]
            summary[k]["mrr" if name == "rr" else name] = mean(values) if values else None
    return summary, rows


def configure(parser):
    parser.add_argument("--labels", choices=["silver", "human"], default="silver")
    parser.add_argument("--top-k", nargs="+", type=int, default=[1, 3, 5])
    parser.add_argument("--output", type=Path)
    parser.add_argument("--directory", type=Path, default=ROOT / "data/processed/mill")
    parser.add_argument("--reviews", type=Path, default=REVIEW)
    parser.set_defaults(handler=main, parser=parser)


def main(args):
    try:
        if min(args.top_k) < 1 or len(set(args.top_k)) != len(args.top_k):
            raise ValueError("Use distinct positive cutoffs")
        corpus, queries, pool = load(args.directory)
        labels = pool
        if args.labels == "human":
            reviews = read_reviews(args.reviews, pool)
            labels = {q: r for q, r in reviews.items() if r.keys() == pool[q].keys()}
            if not labels:
                raise ValueError("Complete the ten reviews for at least one question first")
        summary, rows = evaluate(corpus, queries, labels, args.top_k)
        report = dict(dataset="mill_v1", retriever="bm25", labels=args.labels,
                      questions=len(labels), without_positive=[q for q in labels if not any(labels[q].values())],
                      scope="Pooled judgments only. Unjudged hits receive zero gain.", scores=summary)
        print(json.dumps(report, indent=2))
        if args.output:
            args.output.mkdir(parents=True, exist_ok=False)
            (args.output / "summary.json").write_text(json.dumps(report, indent=2) + "\n")
            (args.output / "per_query.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    except (KeyError, OSError, ValueError) as exc:
        args.parser.error(str(exc))
