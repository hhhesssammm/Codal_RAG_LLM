"""Registry-driven command surface shared with the research workspace."""

from pathlib import Path
from codal_rag.experiments.registry import PRIMARY, REGISTRY, Settings
from codal_rag.storage.json_io import load_json


def configure(commands):
    from codal_rag.experiments.manager import DIAGNOSTICS

    for action in ("freeze", "verify-freeze"):
        parser = commands.add_parser(action)
        for option in ("dataset", "settings", "study") + (
            ("audit", "selection", "decision") if action == "freeze" else ()
        ):
            parser.add_argument("--" + option, type=Path, required=True)
    select = commands.add_parser("compare-encoders")
    for option in ("dataset", "settings", "revisions", "output"):
        select.add_argument("--" + option, type=Path, required=True)
    packet = commands.add_parser("review-packet")
    for option in ("dataset", "runs", "output"):
        packet.add_argument("--" + option, type=Path, required=True)
    for name in ("thesis", "diagnostic"):
        parser = commands.add_parser(name, help="Run a frozen CodalBench snapshot")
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
        parser.add_argument("--study", type=Path)
        parser.add_argument("--user-scopes", type=Path)
        parser.add_argument("--rerun-reason")
        parser.add_argument("--resume", action="store_true")
        parser.add_argument("--runs", type=Path, required=True)
    parser = commands.add_parser(
        "score", help="Evaluate immutable v4 or historical v3.1 results"
    )
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--runs", type=Path, required=True)
    parser.add_argument(
        "--basis",
        choices=["deterministic", "human", "llm", "hybrid"],
        default="deterministic",
    )
    parser.add_argument("--partial", action="store_true")
    parser.add_argument("--judgments", type=Path)
    parser.add_argument("--review-key", type=Path)
    cancel = commands.add_parser("cancel")
    cancel.add_argument("--runs", type=Path, required=True)
    audit = commands.add_parser("conversion-audit")
    audit.add_argument("--dataset", type=Path)
    audit.add_argument("--decision", type=Path)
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
        if args.dataset or args.decision:
            if not args.dataset or not args.decision:
                raise ValueError("Paired audit needs both dataset and decision")
            from codal_rag.documents.audit import conversion_report
            from codal_rag.storage.json_io import save_once

            result = conversion_report(
                load_json(args.reference),
                load_json(args.predicted),
                load_json(args.dataset)["documents"],
                load_json(args.decision),
            )
            return save_once(result, args.output)
        return save_json(
            audit(load_json(args.reference), load_json(args.predicted)), args.output
        )
    if args.command == "cancel":
        (args.runs / "CANCEL").touch()
        return "Cancellation requested"
    data = load_json(args.dataset)
    if args.command in ("freeze", "verify-freeze"):
        from codal_rag.experiments.freeze import freeze, verify_freeze

        cfg = Settings(**load_json(args.settings))
        if args.command == "verify-freeze":
            return verify_freeze(args.study, data, app, cfg)["hash"]
        return freeze(
            args.study,
            data,
            app,
            cfg,
            audit=args.audit,
            selection=args.selection,
            decision=args.decision,
        )
    if args.command == "compare-encoders":
        from codal_rag.experiments.development import compare_encoders
        from codal_rag.storage.json_io import save_json

        if args.output.exists():
            raise FileExistsError(args.output)
        return save_json(
            compare_encoders(
                data,
                Settings(**load_json(args.settings)),
                load_json(args.revisions),
                args.output.parent,
            ),
            args.output,
        )
    if args.command == "review-packet":
        from codal_rag.evaluation.packets import packets

        return packets(data, args.runs, args.output)
    if args.command == "score":
        decisions = load_json(args.judgments) if args.judgments else None
        if args.review_key:
            from codal_rag.evaluation.packets import reconcile

            if decisions is None:
                raise ValueError("Review packet required")
            decisions = reconcile(load_json(args.review_key), decisions)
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
                partial=args.partial,
                judgments=decisions,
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
        study=args.study,
        user_scopes=load_json(args.user_scopes) if args.user_scopes else None,
        rerun_reason=args.rerun_reason,
        diagnostic=args.command == "diagnostic",
    )
