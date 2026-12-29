"""Mill pilot pool, with independent machine and reviewer judgments."""

import csv
import hashlib
import json

from symposion.knowledge.corpus import Corpus
from symposion.paths import PACKAGE, ROOT

BASE = PACKAGE / "data/mill_v1"
REVIEW = ROOT / "data/evaluation/mill_v1/qrels.tsv"


def load(directory):
    corpus = Corpus(directory)
    queries = {q["id"]: q for q in map(json.loads, (BASE / "queries.jsonl").read_text().splitlines())}
    silver = {qid: {} for qid in queries}
    with (BASE / "silver.tsv").open(encoding="utf-8") as file:
        for row in csv.DictReader(file, delimiter="\t"):
            key = row["passage_id"]
            if hashlib.sha256(corpus.read(key).text.encode()).hexdigest() != row["text_sha256"]:
                raise ValueError(f"Passage text changed: {key}")
            grades = silver[row["query_id"]]
            if key in grades or row["grade"] not in ("0", "1", "2"):
                raise ValueError(f"Invalid judgment: {key}")
            grades[key] = int(row["grade"])
    return corpus, queries, silver


def read_reviews(path, pool):
    reviews = {qid: {} for qid in pool}
    if path.exists():
        with path.open(encoding="utf-8") as file:
            for qid, key, grade in csv.reader(file, delimiter="\t"):
                if key not in pool.get(qid, {}) or grade not in ("0", "1", "2"):
                    raise ValueError(f"Invalid review: {qid} {key}")
                reviews[qid][key] = int(grade)
    return reviews
