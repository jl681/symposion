"""Generate a self-contained offline review page."""

import hashlib
import json
import random
from pathlib import Path

from symposion.paths import ROOT

from .dataset import load


def configure(parser):
    parser.add_argument("--directory", type=Path, default=ROOT / "data/processed/mill")
    parser.add_argument("--output", type=Path, default=ROOT / "runs/mill-review.html")


def render(corpus, queries, silver):
    rows = []
    for q, items in silver.items():
        keys = sorted(items)
        random.Random(q).shuffle(keys)
        for key in keys:
            p = corpus.read(key)
            rows.append(dict(id=q, question=queries[q]["text"], need=queries[q]["need"],
                             passage=key, grade=items[key], text=p.text,
                             source=f"{p.title} · Chapter {p.chapter} · ¶ {p.paragraph} · {key}"))
    data = json.dumps(rows).replace("<", r"\u003c")
    version = hashlib.sha256(data.encode()).hexdigest()[:16]
    template = Path(__file__).with_name("review.html").read_text(encoding="utf-8")
    return template.replace("__VERSION__", version).replace("__DATA__", data)


def main(args):
    try:
        page = render(*load(args.directory))
        args.output.parent.mkdir(exist_ok=True, parents=True)
        args.output.write_text(page, encoding="utf-8")
        print(args.output.resolve().as_uri())
    except (OSError, KeyError, ValueError) as exc:
        args.parser.error(str(exc))
