"""Evaluate retrieval, memory, routing and debate topologies."""

import json
from pathlib import Path
from statistics import mean

from symposion.paths import ROOT
from .dataset import REVIEW, load, read_reviews
from .metrics import score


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
    from . import debate_memory_ablation, debate_memory_costs, debate_memory_judge, debate_memory_retrieval
    from . import costs, extraction, memory_retrieval, memory_answers, memory_isolation, routing, termination
    from . import topology, topology_budget, topology_costs, topology_dataset, topology_fixed, topology_rubric, topology_judge, topology_quality

    targets = parser.add_subparsers(dest="target", required=True)
    topology.configure(targets.add_parser("topology", help=topology.__doc__))
    topology_fixed.configure(targets.add_parser("topology-freeze", help=topology_fixed.__doc__))
    topology_dataset.configure(targets.add_parser("topology-dataset", help=topology_dataset.__doc__))
    topology_rubric.configure(targets.add_parser("topology-rubric", help=topology_rubric.__doc__))
    topology_judge.configure(targets.add_parser("topology-judge", help=topology_judge.__doc__))
    topology_quality.configure(targets.add_parser("topology-quality", help=topology_quality.__doc__))
    topology_costs.configure(targets.add_parser("topology-costs", help=topology_costs.__doc__))
    topology_budget.configure(targets.add_parser("topology-budget", help=topology_budget.__doc__))
    termination.configure(targets.add_parser("termination", help=termination.__doc__))
    routing.configure(targets.add_parser("routing", help=routing.__doc__))
    costs.configure(targets.add_parser("costs", help=costs.__doc__))
    extraction.configure(targets.add_parser("extraction", help=extraction.__doc__))
    memory_retrieval.configure(targets.add_parser("memory-retrieval", help=memory_retrieval.__doc__))
    memory_answers.configure(targets.add_parser("memory-answers", help=memory_answers.__doc__))
    memory_isolation.configure(targets.add_parser("memory-isolation", help=memory_isolation.__doc__))
    debate_memory_retrieval.configure(
        targets.add_parser("debate-memory-retrieval", help=debate_memory_retrieval.__doc__))
    debate_memory_ablation.configure(
        targets.add_parser("debate-memory-ablation", help=debate_memory_ablation.__doc__))
    debate_memory_judge.configure(
        targets.add_parser("debate-memory-judge", help=debate_memory_judge.__doc__))
    debate_memory_costs.configure(
        targets.add_parser("debate-memory-costs", help=debate_memory_costs.__doc__))
    parser = targets.add_parser("retrieval", help="Evaluate BM25 against the Mill pilot pool")
    parser.add_argument("--labels", choices=["silver", "human"], default="silver")
    parser.add_argument("--top-k", nargs="+", type=int, default=[1, 3, 5])
    parser.add_argument("--output", type=Path)
    parser.add_argument("--directory", type=Path, default=ROOT / "data/processed/mill")
    parser.add_argument("--reviews", type=Path, default=REVIEW)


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
