"""Command-line entry points for Symposion."""

import argparse
from importlib import import_module


COMMANDS = {
    "ui": ("cli.ui", "Build an offline, interactive replay of recorded topology experiments."),
    "serve": ("web.serve", "Serve the local debate API and live event streams."),
    "annotate": ("evaluation.retrieval.annotate", "Generate a self-contained offline review page."),
    "evaluate": ("cli.evaluate", "Evaluate corpus retrieval, debate memory, termination and topologies."),
    "debate": ("cli.debate", "Run philosophical debates on a common question."),
    "chat": ("cli.chat", "Chat with Mill using in-memory history and fresh corpus evidence each turn."),
    "run": ("cli.run", "Run a philosophical dialogue turn with search, selective reading and citations."),
    "policy": ("cli.policy", "Ask a model to interpret one passage from Mill on promises."),
    "ingest": ("knowledge.ingestion", "Build a versioned Mill corpus from Gutenberg UTF-8 text files."),
    "import-classics": ("knowledge.import_classics", "Build separate Epictetus and Epicurus corpora from numbered MIT archive texts."),
    "import-chapter": ("knowledge.import_mill", "Expand the bundled samples into Chapter II source blocks in a new directory."),
    "search": ("cli.corpus", "Search corpus passages"),
    "read": ("cli.corpus", "Read corpus passages"),
}


class _CommandParser(argparse.ArgumentParser):
    """Load an adapter only when argparse selects this subcommand."""

    def __init__(self, *args, module, command, **kwargs):
        super().__init__(*args, allow_abbrev=False, **kwargs)
        self.module = module
        self.command = command

    def parse_known_args(self, args=None, namespace=None):
        if self.module:
            module = import_module(f"symposion.{self.module}")
            module.configure(self)
            if hasattr(module, "main"):
                self.set_defaults(handler=module.main, parser=self)
            self.module = None
        return super().parse_known_args(args, namespace)


def add_commands(parser, dest, commands):
    children = parser.add_subparsers(dest=dest, required=True, parser_class=_CommandParser)
    for name, (module, help_text) in commands.items():
        children.add_parser(name, help=help_text, module=module, command=name)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="symposion", description=__doc__)
    add_commands(parser, "command", COMMANDS)
    args = parser.parse_args(argv)
    args.handler(args)
