"""Registry and public-input inspection. Execution is limited to shipped fixtures."""

from pathlib import Path

from codal_rag.benchmark.integration import (
    DATASETS,
    FL,
    CONTEXT,
    POOLS,
    SUPPLIED,
    Selection,
    plan,
    readiness,
)
from codal_rag.experiments.registry import REGISTRY
from codal_rag.storage.json_io import load_json


def configure(commands):
    bench = commands.add_parser(
        "benchmark", help="Inspect protocols or run an offline fixture"
    )
    actions = bench.add_subparsers(dest="action", required=True)
    actions.add_parser("plan")
    for action in ("inspect", "preview"):
        parser = actions.add_parser(action)
        parser.add_argument("--dataset", choices=tuple(DATASETS), required=True)
        parser.add_argument("--track", required=True)
        parser.add_argument("--split", required=True)
        parser.add_argument("--corpus", choices=("none", *POOLS), default="none")
        parser.add_argument("--question-id")
        if action == "inspect":
            source = parser.add_mutually_exclusive_group(required=True)
            source.add_argument(
                "--runtime", type=Path, help="Phase 01 runtime folder only"
            )
            source.add_argument("--snapshot", type=Path, help="CodalBench snapshot")
            parser.add_argument(
                "--markdown",
                type=Path,
                help="Independent FinanceBench representation JSON",
            )
        else:
            parser.add_argument(
                "--methods", nargs="+", choices=(*REGISTRY, CONTEXT), required=True
            )
            parser.add_argument("--runs", type=Path, required=True)
            parser.add_argument("--retrieval-only", action="store_true")
            parser.add_argument("--resume", action="store_true")


def run(args):
    from codal_rag.benchmark.catalog import open_release, codal_snapshot, with_markdown
    from codal_rag.experiments.preview import preview, context_preview

    if args.action == "plan":
        return plan()
    s = Selection(args.dataset, args.track, args.split, args.corpus)
    qid = args.question_id
    if qid is not None and s.dataset == FL.name:
        if not qid.isascii() or not qid.isdecimal():
            raise ValueError("Expected an original integer ID")
        qid = int(qid)
    if args.action == "preview":
        root = preview(
            s,
            args.methods,
            args.runs,
            original_id=qid,
            retrieval_only=args.retrieval_only,
            resume=args.resume,
        )
        manifest = load_json(root / "run.json")
        return dict(
            state=manifest["state"],
            synthetic=True,
            scoring=False,
            tasks=len(manifest["tasks"]),
            run_id=manifest["run_id"],
        )
    if args.snapshot:
        if s.track != "codalbench.thesis":
            raise ValueError("Only CodalBench accepts an annotated snapshot")
        view = codal_snapshot(load_json(args.snapshot), s.split)
    else:
        view = open_release(args.runtime, s)
    if args.markdown:
        view = with_markdown(view, load_json(args.markdown))
    report = readiness(view)
    if qid is not None:
        if s.split in ("test", "OPEN_SOURCE"):
            raise ValueError("Evaluation split is limited to aggregate inventory")
        view.question(qid)
        report["original_id"] = qid
        if s.track == SUPPLIED:
            report["context"] = context_preview(view, qid)
    return report
