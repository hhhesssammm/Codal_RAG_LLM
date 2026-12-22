"""Validate saved task identities and evaluation-only joins before reporting scores."""

import re
from pathlib import Path
from codal_rag.experiments.manager import read_record
from codal_rag.storage.json_io import digest, load_json


def native_plan(run, questions):
    spec = run["spec"]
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
    return planned


def fixture_info(root):
    root = Path(root).resolve()
    run = load_json(root / "run.json")
    view, _, _ = fixture_run(root, run)
    return view, run["spec"]["methods"], run["spec"]["settings"]["repeats"]


def fixture_run(root, run):
    """Match the original full or one-question Phase 03 input hash without regenerating."""
    from dataclasses import asdict
    from codal_rag.benchmark.integration import Selection, settings
    from codal_rag.experiments.preview import fixture, configuration, fixture_inputs
    from codal_rag.experiments.registry import REGISTRY

    spec = run["spec"]
    if not re.fullmatch(r"[a-f0-9]{64}", spec.get("code", "")):
        raise ValueError("Missing or invalid code digest")
    info = spec.get("integration")
    if (
        not info
        or spec.get("mode") != "fixture"
        or spec.get("synthetic") is not True
        or spec.get("official") is not False
        or spec.get("diagnostic") is not False
        or spec.get("user_scopes") is not None
        or type(info.get("retrieval_only")) is not bool
    ):
        raise ValueError("Only saved Phase 03 synthetic previews are allowed")
    view = fixture(
        Selection(**{k: info[k] for k in ("dataset", "track", "split", "corpus")})
    )
    cfg = settings()
    methods = spec["methods"]
    expected = configuration(view, methods, info["retrieval_only"])
    if (
        digest(expected) != digest(info)
        or spec["split"] != view.selection.split
        or spec["dataset_version"] != view.revision
        or spec["corpus_version"] != view.corpus_version
        or spec["corpus_hash"] != digest(view.documents)
        or spec["split_corpus_hash"] != digest([view.identity(), view.documents])
        or spec["provider_hash"] != digest(info["services"])
        or spec["prompts"] != info["prompts"]
        or digest(spec["settings"]) != digest(asdict(cfg))
        or digest(spec["registry"])
        != digest({k: REGISTRY[k].manifest(cfg) for k in methods if k in REGISTRY})
    ):
        raise ValueError("Unexpected preview protocol or corpus")
    candidates = [view.questions, *[(q,) for q in view.questions]]
    questions = next(
        (
            group
            for group in candidates
            if digest([view.identity(), fixture_inputs(view, group)])
            == spec["dataset_hash"]
        ),
        None,
    )
    if not questions:
        raise ValueError("Unknown fixture question subset")
    planned = {
        f"{i}-{m}-{q.original_id}": (q.original_id, m, i)
        for q in questions
        for m in methods
        for i in range(cfg.repeats)
    }
    if (
        type(run["total"]) is not int
        or run["total"] != len(planned)
        or set(run["tasks"]) - planned.keys()
    ):
        raise ValueError("Unknown task or denominator mismatch")
    saved = {}
    for key, entry in run["tasks"].items():
        triple = (entry["qid"], entry["method"], entry["repeat"])
        if digest(triple) != digest(planned[key]) or entry.get(
            "runtime_hash"
        ) != digest(expected):
            raise ValueError("Mismatched method or question")
        raw = (root / entry["path"]).resolve()
        if not raw.is_relative_to(root / "raw") or not raw.is_file():
            raise ValueError("Missing or linked checkpoint")
        record = read_record(root, entry)
        if type(record["question_id"]) is not type(entry["qid"]):
            raise ValueError("Wrong question ID type")
        if record["response"]["status"] != "system_failure":
            if info["retrieval_only"] != (
                record["stop"] == "retrieval_only"
            ) and record["stop"] not in ("no_hits", "ambiguous_scope"):
                raise ValueError("Inconsistent answer mode")
            if info["supplied"] and (record.get("ranking") or record.get("retrieval")):
                raise ValueError("Supplied context cannot have ranked hits")
        _check_ranking(view, record.get("ranking"))
        saved[key] = record
    return view, planned, saved


def native_run(root, run, data):
    """Reuse the v4 snapshot, task plan, validated evidence and immutable predictions."""
    from codal_rag.benchmark.catalog import codal_snapshot
    from codal_rag.experiments.registry import REGISTRY, Settings
    from codal_rag.evaluation.unified import alternatives
    from codal_rag.experiments.freeze import EVALUATION

    spec = run["spec"]
    view = codal_snapshot(data, "development")
    cfg = Settings(**spec["settings"])
    methods = spec["methods"]
    if (
        spec.get("integration")
        or spec["split"] != "development"
        or data["schema_version"] != 4
        or spec["schema_version"] != 4
        or spec["mode"] != data["mode"]
        or data["mode"] != "custom"
        or spec["synthetic"] is not True
        or data["synthetic"] is not True
        or not cfg.smoke
        or spec["diagnostic"]
        or spec["official"]
        or not spec["injected"]
        or not methods
        or len(set(methods)) != len(methods)
        or set(methods) - REGISTRY.keys()
        or not re.fullmatch(r"[a-f0-9]{64}", spec["code"])
        or spec["registry"] != {m: REGISTRY[m].manifest(cfg) for m in methods}
        or spec["evaluation_version"] != EVALUATION
        or spec["dataset_hash"] != data["dataset_hash"]
        or spec["corpus_hash"] != data["corpus_hash"]
    ):
        raise ValueError(
            "Only validated native synthetic development runs are eligible"
        )
    questions = {q["question_id"]: q for q in data["questions"]}
    tasks = native_plan(run, questions)
    planned = {k: (t["qid"], t["method"], t["repeat"]) for k, t in tasks.items()}
    saved = {}
    for key, entry in run["tasks"].items():
        if type(entry["repeat"]) is not int or not (
            root / entry["path"]
        ).resolve().is_relative_to(root / "raw"):
            raise ValueError("Invalid native trial")
        record = read_record(root, entry)
        _check_ranking(view, record.get("ranking"))
        saved[key] = record
    refs = {}
    for question in view.questions:
        q = questions[question.original_id]
        groups = alternatives(q)
        relevance = {}
        if (
            q["annotation_status"] in ("human_validated", "frozen")
            and len(groups) == 1
            and groups[0]
        ):
            relevance = {
                k: dict(level=k, verified=True, complete=True, items=groups[0])
                for k in ("document", "passage", "span")
            }
        refs[question.original_id] = dict(
            answer=q["reference_answer"],
            relevance=relevance,
            answerable=q["answerability"],
        )
    return view, planned, saved, refs


def _check_ranking(view, hits):
    """Validate identities against the active split and CDM, before any private join."""
    if hits is None:
        return
    from codal_rag.evaluation.spans import location

    docs = {d["metadata"]["document_id"]: d for d in view.documents}
    for hit in hits:
        c = hit["chunk"]
        doc = docs.get(c["document_id"])
        if not doc or doc["metadata"]["document_version"] != c["document_version"]:
            raise ValueError("Ranking outside the active corpus")
        blocks = {b["block_id"]: b for b in doc["blocks"]}
        for s in c["source_spans"]:
            key = location(s)
            b = blocks.get(key[2])
            if (
                not b
                or key[:2] != (c["document_id"], c["document_version"])
                or s["end"] > len(b["text"])
                or s.get("page_number") != b.get("page_number")
                or s.get("table_id") != b.get("table_id")
            ):
                raise ValueError("Invalid source coordinates")


def bound_annotations(view, saved, annotations):
    """Optional reviewed labels or structured predictions, never model input."""
    from codal_rag.benchmark.integration import SHARED, SUPPLIED
    from codal_rag.evaluation.official import financebench_label

    if annotations is None:
        return {}
    if type(annotations) is not list or view.selection.track not in (SHARED, SUPPLIED):
        raise ValueError("Invalid annotation contract")
    result = {}
    for item in annotations:
        if not isinstance(item, dict) or set(item) != {
            "task",
            "artifact_hash",
            "fields",
        }:
            raise ValueError("Unexpected annotation fields")
        key = item["task"]
        record = saved.get(key)
        if key in result or not record or item["artifact_hash"] != digest(record):
            raise ValueError("Unknown, duplicate or unbound annotation")
        if record["response"]["status"] in ("system_failure", "not_generated"):
            raise ValueError("Cannot annotate a missing answer")
        fields = item["fields"]
        if not isinstance(fields, dict):
            raise ValueError("Invalid structured output")
        if view.selection.track == SHARED:
            if set(fields) != {"basis", "label", "reviewer_id"}:
                raise ValueError("Expected an independent review")
            fields = dict(fields, artifact_hash=item["artifact_hash"])
            financebench_label(record, fields)
        elif (
            not fields
            or set(fields) - {"numbers", "knowledge", "evidence"}
            or set(fields) & record["response"].keys()
        ):
            raise ValueError("Only non-overlapping structured outputs are permitted")
        result[key] = fields
    return result
