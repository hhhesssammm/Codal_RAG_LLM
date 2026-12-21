"""Explicit network acquisition and an independent offline import command."""

from pathlib import Path

from .acquisition import acquire
from .registry import Corpus
from .snapshot import import_snapshot


def configure_external(commands):
    external = commands.add_parser("external", help="External benchmark data only")
    actions = external.add_subparsers(dest="action", required=True)
    review = actions.add_parser("audit-review")
    for option in ("packet", "annotations", "output"):
        review.add_argument("--" + option, type=Path, required=True)
    review.add_argument("--packet-hash", required=True)
    for name in ("acquire", "import", "documents", "paired-audit", "map-evidence"):
        sub = actions.add_parser(name)
        sub.add_argument("--cache", type=Path, required=True)
        sub.add_argument("--corpus", choices=[c.value for c in Corpus], required=True)
        if name in ("documents", "paired-audit", "map-evidence"):
            sub.add_argument("--snapshot", type=Path, required=True)
        if name == "paired-audit":
            sub.add_argument("--store", type=Path, required=True)
        if name == "acquire":
            sub.add_argument(
                "--repair",
                action="store_true",
                help="Replace damaged objects only after verification",
            )
        else:
            sub.add_argument("--output", type=Path, required=True)


def run_external(args):
    if args.action == "audit-review":
        from .processing import reviewed

        return reviewed(args)
    corpus = Corpus(args.corpus)
    if args.action in ("documents", "paired-audit", "map-evidence"):
        from .processing import prepare

        return prepare(
            args.action,
            args.snapshot,
            args.cache,
            corpus,
            args.output,
            getattr(args, "store", None),
        )
    if args.action == "acquire":
        return acquire(args.cache, corpus, repair=args.repair)
    return import_snapshot(args.cache, args.output, corpus)
