"""Macro means over questions after averaging independent repeats within question."""

from pathlib import Path
from collections import defaultdict
from uuid import uuid4
import csv
import io
import os
from codal_rag.benchmark.schema import validate
from codal_rag.evaluation.judging import review
from codal_rag.evaluation.unified import score, mean
from codal_rag.evaluation.statistics import paired_cluster_bootstrap
from codal_rag.experiments.manager import read_record, now
from codal_rag.experiments.registry import COMPARISONS
from codal_rag.storage.json_io import digest, load_json, save_json


def aggregate(rows):
    keys = sorted({k for r in rows for k in r["metrics"]})

    def eligible(k):
        if k in {
            "claim_precision",
            "claim_recall",
            "claim_f1",
            "grounded_precision",
            "grounded_recall",
            "grounded_claim_f1",
            "recall@5",
            "recall@10",
            "false_abstention_rate",
        }:
            return [r for r in rows if r.get("answerable", True)]
        if k in {"correct_abstention_rate", "false_answer_rate"}:
            return [r for r in rows if not r.get("answerable", False)]
        return rows

    def values(k):
        return [r for r in eligible(k) if r["metrics"].get(k) is not None]

    return {
        k: dict(
            mean=mean(r["metrics"][k] for r in values(k)),
            n=len(values(k)),
            missing=len(eligible(k)) - len(values(k)),
            zeros=sum(r["metrics"][k] == 0 for r in values(k)),
            ineligible=len(rows) - len(eligible(k)),
            companies=len({r["company_id"] for r in values(k)}),
        )
        for k in keys
    }


def group(rows, key):
    groups = defaultdict(list)
    for r in rows:
        groups[r[key]].append(r)
    return {k: aggregate(g) for k, g in groups.items()}


def evaluate(
    data,
    root,
    *,
    mode="deterministic",
    judgments=None,
    judge=None,
    resamples=10000,
    partial=False,
):
    validate(data)
    root = Path(root)
    run = load_json(root / "run.json")
    spec = run["spec"]
    if spec["dataset_hash"] != data["dataset_hash"]:
        raise ValueError("Dataset mismatch")
    from codal_rag.experiments.freeze import EVALUATION, check_registration

    if spec["evaluation_version"] not in ("3.1", EVALUATION):
        raise ValueError("Unknown evaluation version")
    legacy = spec["evaluation_version"] == "3.1"
    if spec.get("official") and (
        mode != spec["basis"]
        or not spec.get("freeze_hash")
        or not spec.get("registration")
    ):
        raise ValueError("Evaluation differs from registered protocol")
    active = check_registration(root, spec) if spec.get("official") else False
    if spec.get("official") and (
        data["mode"] != "proposal"
        or spec["split"] != "test"
        or data["synthetic"]
        or spec["diagnostic"]
    ):
        raise ValueError("Invalid official designation")
    incomplete = run["state"] != "complete" or len(run["tasks"]) != run["total"]
    if incomplete and not partial:
        raise ValueError(
            "Run incomplete. Request a partial audit to inspect missing observations"
        )
    if data["mode"] == "proposal" and resamples != 10000:
        raise ValueError("Proposal requires 10,000 resamples")
    if mode in ("llm", "hybrid") and not judge and not judgments:
        raise ValueError("Supply judge or existing judgments")
    if mode == "human" and judgments is None and not (incomplete and partial):
        raise ValueError("Human review file required")
    if mode == "hybrid" and (not judgments or not judge):
        raise ValueError("Hybrid requires human reviews and a judge")
    if judge and spec["settings"]["judge"] != getattr(judge, "model", None):
        raise ValueError("Judge differs from plan")
    docs = {d["metadata"]["document_id"]: d for d in data["documents"]}
    questions = {q["question_id"]: q for q in data["questions"]}
    expected = {
        (q["question_id"], m, i)
        for q in questions.values()
        if q["split"] == spec["split"]
        for m in spec["methods"]
        for i in range(spec["settings"]["repeats"])
    }
    planned = {
        f"{i}-{m}-{qid}": dict(qid=qid, method=m, repeat=i)
        for qid, m, i in sorted(expected)
    }
    if (
        len(expected) != run["total"]
        or set(run["tasks"]) - planned.keys()
        or any(
            any(item[k] != v for k, v in planned[key].items())
            for key, item in run["tasks"].items()
        )
    ):
        raise ValueError("Task manifest differs from registered comparisons")
    raw = []
    adjudications = {}
    grouped = defaultdict(list)
    for key, task in planned.items():
        q = questions[task["qid"]]
        observed = key in run["tasks"]
        record = (
            read_record(root, run["tasks"][key]) if observed else {"skipped": "not_run"}
        )
        mode_used = mode
        judgment = (judgments or {}).get(key)
        if mode == "hybrid":
            mode_used = "human" if judgment else "llm"
        if record.get("skipped"):
            metrics, decisions = (
                dict.fromkeys(
                    [
                        "grounded_claim_f1",
                        "claim_precision",
                        "claim_recall",
                        "claim_f1",
                        "grounded_precision",
                        "grounded_recall",
                        "system_failure_rate",
                        "correct_abstention_rate",
                        "false_answer_rate",
                    ]
                ),
                [],
            )
            if not spec["diagnostic"]:
                metrics["recall@5"] = None
        else:
            if mode_used == "llm" and judge and record["response"]["claims"]:
                judgment = review(
                    q,
                    record,
                    judge,
                    revision=spec["settings"].get("judge_revision"),
                    docs=docs,
                )
            if (
                spec.get("official")
                and mode_used == "llm"
                and judgment
                and (
                    judgment.get("judge") != spec["settings"]["judge"]
                    or judgment.get("revision") != spec["settings"]["judge_revision"]
                    or judgment.get("prompt") != spec["prompts"]["judge"]
                )
            ):
                raise ValueError("Evaluation judge provenance mismatch")
            metrics, decisions = score(
                q, record, docs, mode_used, judgment, legacy=legacy
            )
            if not spec["diagnostic"]:
                metrics.setdefault("recall@5", None)
        if judgment:
            adjudications[key] = judgment
        row = dict(
            task=key,
            repeat=task["repeat"],
            observed=observed,
            stop=record.get("stop"),
            id=task["qid"],
            method=task["method"],
            type=q["task_type"],
            industry=q["industry"],
            company_id=q["company_id"],
            question_type=q["question_type"],
            answerable=q["answerability"],
            basis=mode_used,
            annotation_status=q["annotation_status"],
            metrics=metrics,
            claims=decisions,
            error=record.get("error_type"),
            skipped=record.get("skipped"),
        )
        raw.append(row)
        grouped[(row["method"], row["id"])].append(row)
    by_method = defaultdict(list)
    for (m, qid), records in grouped.items():
        by_method[m].append(
            dict(
                id=qid,
                answerable=records[0]["answerable"],
                company_id=records[0]["company_id"],
                type=records[0]["type"],
                industry=records[0]["industry"],
                question_type=records[0]["question_type"],
                metrics={k: v["mean"] for k, v in aggregate(records).items()},
            )
        )
    pairs = []
    for a, b in COMPARISONS:
        if a not in by_method or b not in by_method:
            continue
        for metric in ("recall@5", "grounded_claim_f1"):
            stats = paired_cluster_bootstrap(
                by_method[a],
                by_method[b],
                metric,
                resamples=resamples,
                seed=spec["settings"]["seed"],
            )
            pairs.append(
                dict(
                    left=a,
                    right=b,
                    primary=(a, b) == ("B2", "P2"),
                    missing=sum(r["answerable"] for r in by_method[a])
                    - stats["n_questions"],
                    **stats,
                )
            )
    breakdown = {
        m: {
            k: group(rows, k)
            for k in ("company_id", "industry", "type", "question_type")
        }
        for m, rows in by_method.items()
    }
    return dict(
        run_id=run["run_id"],
        run_state=run["state"],
        partial=incomplete,
        missing_observations=sorted(planned.keys() - run["tasks"].keys()),
        official=bool(
            active
            and not incomplete
            and not any(
                r["answerable"] and r["metrics"].get("grounded_claim_f1") is None
                for r in raw
            )
        ),
        superseded=bool(spec.get("official") and not active),
        freeze_hash=spec.get("freeze_hash"),
        registration=spec.get("registration"),
        split=spec["split"],
        settings=spec["settings"],
        preparation=run["preparation"],
        evaluation_version=spec["evaluation_version"],
        created=now(),
        dataset_hash=spec["dataset_hash"],
        corpus_hash=spec["corpus_hash"],
        run_hash=digest(run),
        diagnostic=spec["diagnostic"],
        mode=mode,
        combination="human when present, model otherwise" if mode == "hybrid" else None,
        status="synthetic"
        if data["synthetic"]
        else (
            "deterministic_proxy"
            if mode == "deterministic"
            else (
                "provisional"
                if any(
                    q["annotation_status"] not in ("human_validated", "frozen")
                    for q in questions.values()
                )
                else mode
            )
        ),
        adjudications=adjudications,
        rows=raw,
        paired=pairs,
        breakdown=breakdown,
        overall={k: aggregate(rows) for k, rows in by_method.items()},
        attempts={
            m: aggregate([r for r in raw if r["method"] == m]) for m in by_method
        },
    )


def export(report, root):
    output = Path(root) / ("evaluation-" + uuid4().hex)
    output.mkdir(parents=True, exist_ok=False)
    save_json(report, output / "report.json")
    fields = [
        "task",
        "method",
        "id",
        "basis",
        "annotation_status",
        "company_id",
        "industry",
        "type",
        "error",
        "observed",
        "repeat",
        "skipped",
        "stop",
        "answerable",
    ]
    names = fields + sorted({k for r in report["rows"] for k in r["metrics"]})
    buf = io.StringIO(newline="")
    writer = csv.DictWriter(buf, fieldnames=names)
    writer.writeheader()
    for r in report["rows"]:
        row = {**{k: r.get(k) for k in fields}, **r["metrics"]}
        writer.writerow(
            {
                k: (
                    "'" + v
                    if isinstance(v, str)
                    and v.lstrip().startswith(("=", "+", "-", "@"))
                    else v
                )
                for k, v in row.items()
            }
        )
    tmp = output / "results.tmp"
    tmp.write_bytes(buf.getvalue().encode("utf-8-sig"))
    os.replace(tmp, output / "results.csv")
    return output
