"""Command-line entry points for Symposion."""

import argparse

from symposion.evaluation import annotate, evaluator, viewer
from symposion.agent import chat, demo, dialogue, policy_demo
from symposion.mas import debate
from symposion.web import serve
from symposion.knowledge import corpus, import_classics, import_mill, ingestion


def main(argv=None):
    parser = argparse.ArgumentParser(prog="symposion", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name, module in [
        ("ui", viewer), ("serve", serve), ("annotate", annotate), ("evaluate", evaluator),
        ("debate", debate), ("chat", chat), ("run", dialogue), ("demo", demo),
        ("policy", policy_demo),
        ("ingest", ingestion), ("import-classics", import_classics), ("import-chapter", import_mill),
    ]:
        sub = commands.add_parser(name, help=module.__doc__)
        module.configure(sub)
        sub.set_defaults(handler=module.main, parser=sub)
    corpus.configure(commands)
    args = parser.parse_args(argv)
    args.handler(args)
