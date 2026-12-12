"""One trusted study directory. Detect drift without claiming authentication."""

from collections import Counter
from dataclasses import asdict, replace
from hashlib import sha256
from pathlib import Path
import math
from typing import TypedDict

from codal_rag.benchmark.schema import validate
from codal_rag.evaluation import judging
from codal_rag.evaluation.unified import mean
from codal_rag.experiments.registry import (
    COMPARISONS,
    PRIMARY,
    PROFILES,
    REGISTRY,
    Settings,
)
from codal_rag.indexing import metadata
from codal_rag.pipelines import trial
from codal_rag.pipelines.research import package_fingerprint
from codal_rag.storage.json_io import digest, load_json, save_once

EVALUATION = "4.0"
VERSION = "research-freeze/1"


def _pinned(value):
    return isinstance(value, str) and value.strip().lower() not in (
        "",
        "main",
        "latest",
        "master",
    )


class ResearchFreezeManifest(TypedDict):
    version: str
    created: str
    study: str
    protocol: dict
    sources: dict
    hash: str


def prompts():
    return dict(
        generator=digest(trial.SYSTEM),
        verification=digest(trial.verification_prompt()),
        metadata=digest(metadata.PROMPT),
        judge=digest(judging.PROMPT),
        paired=digest(judging.PAIR),
    )


def provenance():
    from codal_rag.experiments.manager import environment

    env = environment()
    if not env["git_commit"]:
        raise ValueError("Official study requires a source checkout")
    folder = Path(__file__).resolve().parents[3] / "requirements"
    return dict(
        code=package_fingerprint(),
        commit=env["git_commit"],
        python=env["python"],
        packages_hash=digest(env["packages"]),
        locks={
            name: sha256((folder / name).read_bytes()).hexdigest()
            for name in ("research.lock", "full-research.lock")
        },
    )


def selection_result(data, cfg, result):
    ids = {
        q["question_id"]
        for q in data["questions"]
        if q["split"] == "development" and q["answerability"]
    }
    original = Settings(**result["settings"])
    if (
        result.get("version") != "selection/1"
        or result["dataset_hash"] != data["dataset_hash"]
        or result["split"] != "development"
        or result["n"] != len(ids)
        or not ids
        or set(result["models"]) != set(PROFILES)
        or result["code"] != package_fingerprint()
        or replace(
            original, embedding=cfg.embedding, embedding_revision=cfg.embedding_revision
        )
        != cfg
    ):
        raise ValueError("Development comparison mismatch")
    scores = {}
    for name, row in result["models"].items():
        revision = row["profile"]["revision"]
        profile = replace(cfg, embedding=name, embedding_revision=revision).profile()
        if (
            not _pinned(revision)
            or profile != row["profile"]
            or set(row["scores"]) != {"B1", "P1"}
        ):
            raise ValueError("Invalid development profile")
        for arm in row["scores"].values():
            if set(arm) != ids or any(
                type(v) not in (float, int) or not math.isfinite(v) or not 0 <= v <= 1
                for v in arm.values()
            ):
                raise ValueError("Development-only scores required")
        scores[name] = mean(mean(row["scores"][k].values()) for k in ("B1", "P1"))
        if scores[name] != row["mean_recall_at_5"]:
            raise ValueError("Encoder mean mismatch")
    eligible = {k for k, v in scores.items() if v == max(scores.values())}
    if (
        set(result["eligible"]) != eligible
        or cfg.embedding not in eligible
        or cfg.profile() != result["models"][cfg.embedding]["profile"]
    ):
        raise ValueError("Selected encoder is not a development winner")
    return dict(
        result_hash=digest(result),
        means=scores,
        eligible=sorted(eligible),
        selected=cfg.profile(),
    )


def _protocol(data, app, cfg, audit, selection, decision):
    validate(data)
    if data["mode"] != "proposal" or data["synthetic"] or data["schema_version"] != 4:
        raise ValueError("Freeze needs a reviewed proposal v4 dataset")
    if not isinstance(decision, dict) or not all(
        isinstance(decision.get(k), str) and decision[k].strip()
        for k in ("reviewer", "reason", "basis", "rater_participation")
    ):
        raise ValueError("Register decision, evaluation basis and rater participation")
    basis = decision["basis"]
    if basis not in ("deterministic", "llm", "human", "hybrid") or (
        basis in ("llm", "hybrid") and not cfg.judge
    ):
        raise ValueError("Invalid registered evaluation basis")
    versions = [
        cfg.generator,
        cfg.generator_revision,
        cfg.embedding_revision,
        cfg.reranker,
        cfg.reranker_revision,
    ]
    for name in ("tokenizer", "judge", "verifier"):
        if getattr(cfg, name):
            versions.extend([getattr(cfg, name), getattr(cfg, name + "_revision")])
    if (
        cfg.version != Settings().version
        or cfg.estimate_tokens
        or cfg.smoke
        or not all(_pinned(v) for v in versions)
    ):
        raise ValueError("Official study requires pinned models and exact tokenizer")
    from codal_rag.documents.audit import verify_report

    verify_report(audit, data["documents"])
    selected = selection_result(data, cfg, selection)
    docs = [d["metadata"] for d in data["documents"]]
    questions = data["questions"]
    return dict(
        dataset_hash=data["dataset_hash"],
        corpus_hash=data["corpus_hash"],
        versions=[data["dataset_version"], data["corpus_version"]],
        companies={m["company_id"]: [m["split"], m["industry"]] for m in docs},
        reports=docs,
        conversion_hash=digest(audit),
        development=selected,
        ground_truth=dict(
            states=dict(Counter(q["annotation_status"] for q in questions)),
            reviewers=len({q["reviewer_id"] for q in questions}),
            origins=dict(Counter(q["question_origin"] for q in questions)),
        ),
        decision=decision,
        settings=asdict(cfg),
        settings_hash=digest(asdict(cfg)),
        provider_hash=digest(app.llm.base_url),
        tokenizer=[
            cfg.tokenizer or cfg.generator,
            cfg.tokenizer_revision if cfg.tokenizer else cfg.generator_revision,
        ],
        verifier=trial.verifier_identity(cfg),
        generation=dict(temperature=0, output=cfg.output_tokens),
        prompts=prompts(),
        registry={k: asdict(REGISTRY[k]) for k in PRIMARY},
        runtime=provenance(),
        evaluation=dict(
            version=EVALUATION,
            metrics=["recall@5", "grounded_claim_f1"],
            primary=["B2", "P2"],
            comparisons=[
                [a, b] for a, b in COMPARISONS if a in PRIMARY and b in PRIMARY
            ],
            direction="right_minus_left",
            structural=[["B6", "P2"], ["A1", "P2"]],
            bootstrap=10000,
            seed=cfg.seed,
            unit="company",
            aggregation="repeats_then_question_macro",
            failure="attempted_answerable_no_output_zero",
            missing="unrun_missing",
            controls="separate",
        ),
    )


def freeze(folder, data, app, cfg, *, audit, selection, decision):
    from codal_rag.experiments.manager import now

    sources = {
        k: str(Path(p).resolve())
        for k, p in dict(audit=audit, selection=selection, decision=decision).items()
    }
    protocol = _protocol(
        data, app, cfg, **{k: load_json(p) for k, p in sources.items()}
    )
    record = dict(
        version=VERSION,
        created=now(),
        study=str(Path(folder).resolve()),
        protocol=protocol,
        sources=sources,
    )
    return save_once(dict(record, hash=digest(record)), Path(folder) / "freeze.json")


def verify_freeze(folder, data, app, cfg) -> ResearchFreezeManifest:
    if not folder or not (Path(folder) / "freeze.json").is_file():
        raise ValueError("Test requires a research freeze")
    record = load_json(Path(folder) / "freeze.json")
    if (
        record.get("study") != str(Path(folder).resolve())
        or record.get("version") != VERSION
        or record.get("hash")
        != digest({k: v for k, v in record.items() if k != "hash"})
    ):
        raise ValueError("Research freeze integrity mismatch")
    try:
        current = _protocol(
            data, app, cfg, **{k: load_json(p) for k, p in record["sources"].items()}
        )
    except (OSError, KeyError, TypeError) as exc:
        raise ValueError("Missing or malformed freeze dependency") from exc
    if digest(current) != digest(record["protocol"]):
        raise ValueError("Protocol changed after freeze")
    return record


def _registrations(journal, freeze_hash):
    previous = None
    files = sorted(journal.glob("*.json"))
    for i, path in enumerate(files, 1):
        row = load_json(path)
        if (
            path.name != f"{i:06}.json"
            or row["freeze"] != freeze_hash
            or row["parent"] != (digest(previous) if previous else None)
        ):
            raise ValueError("Broken registration chain")
        previous = row
        yield row


def register(folder, manifest, root, *, resume, reason=None, spec_hash=None):
    """Only the current registered attempt can be resumed. Never overwrite a record."""
    from codal_rag.experiments.manager import now

    journal = Path(folder) / "registrations"
    history = list(_registrations(journal, manifest["hash"]))
    previous = history[-1] if history else None
    root = Path(root).resolve()
    if resume:
        if (
            reason
            or not previous
            or previous["root"] != str(root)
            or previous["spec_hash"] != spec_hash
        ):
            raise ValueError("Cannot resume superseded or unregistered attempt")
        return previous
    if root.exists():
        raise FileExistsError(root)
    prior = None
    if previous:
        if not reason or not reason.strip():
            raise ValueError(
                "Official run already registered. Document the software defect"
            )
        old = load_json(Path(previous["root"]) / "run.json")
        if (
            old["state"] not in ("interrupted", "cancelled", "complete")
            or old["spec"]["registration"] != previous
        ):
            raise ValueError("Previous run active or mismatched")
        prior = dict(run_id=old["run_id"], state=old["state"], hash=digest(old))
    item = dict(
        freeze=manifest["hash"],
        study=str(Path(folder).resolve()),
        spec_hash=spec_hash,
        root=str(root),
        registered=now(),
        reason=reason,
        previous=prior,
        parent=digest(previous) if previous else None,
    )
    save_once(item, journal / f"{len(history) + 1:06}.json")
    return item


def check_registration(root, spec):
    """Read-only check. A superseded run remains inspectable but never current."""
    item = spec["registration"]
    study = Path(item["study"])
    record = load_json(study / "freeze.json")
    if (
        item["freeze"] != spec["freeze_hash"]
        or spec["freeze_hash"] != record.get("hash")
        or digest({k: v for k, v in record.items() if k != "hash"}) != item["freeze"]
        or record["study"] != str(study.resolve())
        or item["root"] != str(Path(root).resolve())
        or item["spec_hash"]
        != digest({k: v for k, v in spec.items() if k != "registration"})
    ):
        raise ValueError("Official run provenance mismatch")
    records = list(_registrations(study / "registrations", item["freeze"]))
    if item not in records:
        raise ValueError("Unknown official attempt")
    return records[-1] == item
