"""Build an offline, interactive replay of recorded topology experiments."""

from pathlib import Path

from symposion.paths import ROOT


def configure(parser):
    parser.add_argument("--run", type=Path, help="One completed topology run")
    parser.add_argument("--dataset", type=Path)
    parser.add_argument("--judge", type=Path)
    parser.add_argument("--output", type=Path, default=ROOT / "runs/symposion.html")


def main(args):
    from symposion.replay.loader import load_batches
    from symposion.replay.renderer import render_html

    try:
        if args.output.suffix.lower() != ".html":
            raise ValueError("Expected an HTML output path")
        batches = load_batches(ROOT / "runs", run=args.run, dataset=args.dataset, judge=args.judge)
        html = render_html(batches)
        args.output.parent.mkdir(exist_ok=True, parents=True)
        args.output.write_text(html, encoding="utf-8")
        print(args.output.resolve().as_uri())
    except (OSError, ValueError, KeyError, TypeError) as exc:
        args.parser.error(str(exc))
