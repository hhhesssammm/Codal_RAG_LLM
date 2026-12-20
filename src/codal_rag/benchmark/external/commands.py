"""Explicit network acquisition and an independent offline import command."""

from pathlib import Path

from .acquisition import acquire
from .registry import Corpus
from .snapshot import import_snapshot


def configure_external(commands):
    external = commands.add_parser("external", help="External benchmark data only")
    actions = external.add_subparsers(dest="action", required=True)
    for name in ("acquire", "import"):
        sub = actions.add_parser(name)
        sub.add_argument("--cache", type=Path, required=True)
        sub.add_argument("--corpus", choices=[c.value for c in Corpus], required=True)
        if name == "acquire":
            sub.add_argument(
                "--repair",
                action="store_true",
                help="Replace damaged objects only after verification",
            )
        else:
            sub.add_argument("--output", type=Path, required=True)


def run_external(args):
    corpus = Corpus(args.corpus)
    if args.action == "acquire":
        return acquire(args.cache, corpus, repair=args.repair)
    return import_snapshot(args.cache, args.output, corpus)
