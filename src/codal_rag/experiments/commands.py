"""Registry-driven command surface shared with the research workspace."""

from pathlib import Path
from codal_rag.experiments.registry import PRIMARY, REGISTRY, Settings
from codal_rag.storage.json_io import load_json


def configure(commands):
    from codal_rag.experiments.manager import DIAGNOSTICS

    for name in ("thesis", "diagnostic"):
        parser = commands.add_parser(name, help="Run a frozen CodalBench v3 snapshot")
        parser.add_argument(
            "--methods",
            nargs="+",
            choices=list(REGISTRY) if name == "thesis" else DIAGNOSTICS,
            default=PRIMARY if name == "thesis" else DIAGNOSTICS,
        )
        parser.add_argument("--dataset", type=Path, required=True)
        parser.add_argument("--settings", type=Path, required=True)
        parser.add_argument(
            "--split", choices=["development", "test"], default="development"
        )
        parser.add_argument("--allow-test", action="store_true")
        parser.add_argument("--resume", action="store_true")
        parser.add_argument("--runs", type=Path, required=True)
    parser = commands.add_parser("score", help="Evaluate immutable v3 results")
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--runs", type=Path, required=True)
    parser.add_argument(
        "--basis",
        choices=["deterministic", "human", "llm", "hybrid"],
        default="deterministic",
    )
    parser.add_argument("--judgments", type=Path)
    cancel = commands.add_parser("cancel")
    cancel.add_argument("--runs", type=Path, required=True)
    audit = commands.add_parser("conversion-audit")
    for option in ("reference", "predicted", "output"):
        audit.add_argument("--" + option, type=Path, required=True)


def run(args, app):
    from codal_rag.experiments.manager import execute, make_client
    from codal_rag.experiments.report import evaluate, export

    if args.command == "conversion-audit":
        from codal_rag.documents.audit import audit
        from codal_rag.storage.json_io import save_json

        if args.output.exists():
            raise FileExistsError(args.output)
        return save_json(
            audit(load_json(args.reference), load_json(args.predicted)), args.output
        )
    if args.command == "cancel":
        (args.runs / "CANCEL").touch()
        return "Cancellation requested"
    data = load_json(args.dataset)
    if args.command == "score":
        plan = Settings(**load_json(args.runs / "run.json")["spec"]["settings"])
        judge = (
            make_client(app, plan, plan.judge)
            if args.basis in ("llm", "hybrid")
            else None
        )
        return export(
            evaluate(
                data,
                args.runs,
                mode=args.basis,
                judgments=load_json(args.judgments) if args.judgments else None,
                judge=judge,
            ),
            args.runs,
        )
    return execute(
        data,
        app,
        Settings(**load_json(args.settings)),
        args.methods,
        args.runs,
        split=args.split,
        resume=args.resume,
        allow_test=args.allow_test,
        diagnostic=args.command == "diagnostic",
    )
