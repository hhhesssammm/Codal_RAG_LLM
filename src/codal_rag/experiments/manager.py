"""Atomic question checkpoints. Separate the private snapshot from runtime inputs."""

from datetime import datetime, timezone
from dataclasses import replace, asdict
import importlib.metadata
import logging
import os
from pathlib import Path
import platform
import random
import subprocess
from uuid import uuid4

from codal_rag.benchmark.schema import public, validate
from codal_rag.experiments.registry import REGISTRY, PRIMARY
from codal_rag.experiments.freeze import EVALUATION, verify_freeze, register, prompts
from codal_rag.extraction.tokens import ModelCounter, Estimate
from codal_rag.indexing.metadata import MetadataCache
from codal_rag.llm.client import LLMClient
from codal_rag.pipelines.research import package_fingerprint
from codal_rag.pipelines.trial import trial, empty, verifier_identity
from codal_rag.retrieval.thesis import Corpus
from codal_rag.storage.json_io import save_json, load_json, digest

LOG = logging.getLogger(__name__)
DIAGNOSTICS = ("oracle", "llm_only")


class CheckpointMismatch(ValueError):
    pass


def now():
    return datetime.now(timezone.utc).isoformat()


def environment():
    try:
        head = subprocess.check_output(
            ["git", "rev-parse", "HEAD"],
            cwd=Path(__file__).parent,
            stderr=subprocess.DEVNULL,
            encoding="utf-8",
        ).strip()
    except (OSError, subprocess.CalledProcessError):
        head = None
    return dict(
        git_commit=head,
        python=platform.python_version(),
        platform=platform.platform(),
        cpu=platform.processor(),
        logical_cores=os.cpu_count(),
        machine=platform.machine(),
        packages={
            d.name: d.version for d in importlib.metadata.distributions() if d.name
        },
    )


def make_client(app, cfg, name):
    return LLMClient(
        replace(
            app.llm,
            model=name,
            max_output_tokens=cfg.output_tokens,
            temperature=0.0,
            max_retries=0,
            timeout=cfg.timeout,
        )
    )


def token_counter(cfg):
    if cfg.estimate_tokens:
        return Estimate()
    from transformers import AutoTokenizer

    model, revision = cfg.effective_tokenizer
    tokenizer = AutoTokenizer.from_pretrained(model, revision=revision or None)
    return ModelCounter(tokenizer)


def read_record(root, task):
    path = (root / task["path"]).resolve()
    if not path.is_relative_to((root / "raw").resolve()):
        raise ValueError("Invalid checkpoint path")
    record = load_json(path)
    if digest(record) != task["sha"] or (record["question_id"], record["method"]) != (
        task["qid"],
        task["method"],
    ):
        raise ValueError("Artifact digest or identity mismatch")
    if "runtime_hash" in task and digest(record.get("runtime")) != task["runtime_hash"]:
        raise ValueError("Artifact runtime identity mismatch")
    return record


def execute(
    data,
    app,
    cfg,
    methods,
    root,
    *,
    split="development",
    allow_test=False,
    resume=False,
    diagnostic=False,
    generator=None,
    verifier=None,
    counter=None,
    reranker=None,
    cancel=None,
    user_scopes=None,
    study=None,
    rerun_reason=None,
):
    validate(data)
    if split not in ("development", "test") or split == "test" and not allow_test:
        raise ValueError("Test requires explicit authorization")
    if (
        not methods
        or len(methods) != len(set(methods))
        or set(methods) - set(DIAGNOSTICS if diagnostic else REGISTRY)
    ):
        raise ValueError("Unknown, duplicate or unisolated experiment methods")
    if not data["synthetic"] and any(
        x is not None for x in (generator, verifier, counter, reranker)
    ):
        raise ValueError("Injected services require explicit synthetic labeling")
    if cfg.smoke and (not data["synthetic"] or generator is None):
        raise ValueError("Smoke requires synthetic data and injected service")
    if data["mode"] == "proposal":
        if (
            cfg.estimate_tokens
            or not cfg.generator_revision
            or (not diagnostic and not cfg.embedding_revision)
        ):
            raise ValueError(
                "Pin model revisions and actual tokenizer for proposal runs"
            )
        if any(m in ("B3", "B4") for m in methods) and not cfg.reranker_revision:
            raise ValueError("Pin reranker revision")
        if cfg.judge and not cfg.judge_revision:
            raise ValueError("Pin evaluation judge revision")
        if cfg.verifier and not cfg.verifier_revision:
            raise ValueError("Pin verifier revision")
        if cfg.tokenizer and not cfg.tokenizer_revision:
            raise ValueError("Pin separate tokenizer")
        if any(x is not None for x in (generator, verifier, counter, reranker)):
            raise ValueError("No injected services in proposal runs")
    frozen = None
    official = False
    if data["mode"] == "proposal" and split == "test":
        frozen = verify_freeze(study, data, app, cfg)
        if not diagnostic and set(methods).intersection(PRIMARY):
            if set(methods) != set(PRIMARY):
                raise ValueError(
                    "Official test requires exactly the nine primary methods"
                )
            official = True
    if rerun_reason and not official:
        raise ValueError("Rerun reasons belong to official registrations")
    selected = [q for q in data["questions"] if q["split"] == split]
    if not selected:
        raise ValueError("No questions in selected split")
    if user_scopes is not None:
        if (
            not isinstance(user_scopes, dict)
            or set(user_scopes) - {q["question_id"] for q in selected}
            or not set(methods) <= {"E0", "E1", "E2", "E3"}
        ):
            raise ValueError("User scopes are separate inputs for E experiments only")
    documents = [d for d in data["documents"] if d["metadata"]["split"] == split]
    spec = dict(
        settings=asdict(cfg),
        embedding=cfg.profile(),
        split=split,
        methods=list(methods),
        schema_version=4,
        official=official,
        user_scopes=user_scopes,
        effective_verifier=verifier_identity(cfg)
        if not diagnostic and any(REGISTRY[k].verify for k in methods)
        else None,
        freeze_hash=frozen["hash"] if frozen else None,
        basis=frozen["protocol"]["decision"]["basis"] if official else None,
        dataset_hash=data["dataset_hash"],
        corpus_hash=data["corpus_hash"],
        split_corpus_hash=digest(documents),
        dataset_version=data["dataset_version"],
        corpus_version=data["corpus_version"],
        mode=data["mode"],
        diagnostic=diagnostic,
        synthetic=data["synthetic"],
        evaluation_version=EVALUATION,
        code=package_fingerprint(),
        provider_hash=digest(app.llm.base_url),
        injected=generator is not None,
        prompts=prompts(),
        registry={k: REGISTRY[k].manifest(cfg) for k in methods if k in REGISTRY},
    )
    root = Path(root)
    if official:
        spec["registration"] = register(
            study,
            frozen,
            root,
            resume=resume,
            reason=rerun_reason,
            spec_hash=digest(spec),
        )
    return _run(
        root,
        spec,
        cfg,
        documents,
        selected,
        methods,
        app=app,
        generator=generator,
        verifier=verifier,
        reranker=reranker,
        counter=counter,
        cancel=cancel,
        resume=resume,
    )


def _run(
    root,
    spec,
    cfg,
    documents,
    selected,
    methods,
    *,
    app,
    generator,
    verifier,
    reranker,
    counter,
    cancel,
    resume,
):
    """Common checkpoint, preparation, retry and cancellation loop after admission."""
    diagnostic = spec["diagnostic"]
    user_scopes = spec["user_scopes"]
    preview = spec.get("integration")
    runtime_hash = digest(preview) if preview else None
    if preview and (
        not cfg.smoke
        or not spec["synthetic"]
        or diagnostic
        or any(x is None for x in (generator, verifier, reranker, counter))
    ):
        raise ValueError("Offline integrations require fixture services")
    manifest = root / "run.json"
    if resume:
        run = load_json(manifest)
        if run["spec"] != spec:
            raise ValueError("Dataset, code, provider or settings mismatch")
        versions = environment()
        if any(versions[key] != run["runtime"][key] for key in ("python", "packages")):
            raise ValueError("Dependency mismatch on resume")
        if run["state"] == "complete":
            raise ValueError("Run already complete")
        if preview:
            valid = {
                (q["question_id"], m, i)
                for q in selected
                for m in methods
                for i in range(cfg.repeats)
            }
            for key, entry in run["tasks"].items():
                qid, name, rep = entry["qid"], entry["method"], entry["repeat"]
                if (
                    entry.get("runtime_hash") != runtime_hash
                    or key != f"{rep}-{name}-{qid}"
                    or (qid, name, rep) not in valid
                ):
                    raise CheckpointMismatch("Unexpected integration task")
        for task in run["tasks"].values():
            read_record(root, task)
    else:
        root.mkdir(parents=True, exist_ok=False)
        run = dict(
            run_id=uuid4().hex,
            spec=spec,
            runtime=environment(),
            started=now(),
            tasks={},
            state="running",
            total=len(methods) * len(selected) * cfg.repeats,
            preparation={},
        )
    run.update(state="running", ended=None)
    save_json(run, manifest)
    try:
        generator = generator or make_client(app, cfg, cfg.generator)
        verifier = verifier or (
            make_client(app, cfg, cfg.verifier) if cfg.verifier else generator
        )
        counter = counter or token_counter(cfg)
        corpus = (
            None
            if diagnostic or (preview and preview["supplied"])
            else Corpus(
                documents,
                cfg,
                MetadataCache(
                    root.parent / ".metadata",
                    spec["provider_hash"],
                    spec["split_corpus_hash"],
                ),
                client=generator,
                reranker=reranker,
            )
        )
        previously_prepared = run["preparation"].copy()
        for rep in range(cfg.repeats):
            tasks = [(q, m) for q in selected for m in methods]
            random.Random(cfg.seed + rep).shuffle(tasks)
            for q, name in tasks:
                qid = q["question_id"]
                key = f"{rep}-{name}-{qid}"
                if key in run["tasks"]:
                    continue
                if (root / "CANCEL").exists() or cancel and cancel():
                    run.update(state="cancelled", ended=now())
                    save_json(run, manifest)
                    return root
                entry = dict(qid=qid, method=name, repeat=rep, attempts=[])
                if name == "oracle" and not q["answerability"]:
                    record = dict(
                        question_id=qid,
                        method=name,
                        diagnostic=True,
                        skipped="no_gold_evidence",
                    )
                else:
                    for attempt in range(cfg.retries + 1):
                        try:
                            if preview and preview["supplied"]:
                                from codal_rag.pipelines.trial import supplied_trial

                                record = supplied_trial(q, cfg, generator, counter)
                            elif diagnostic:
                                from codal_rag.evaluation.oracle import (
                                    diagnostic as evaluate_diagnostic,
                                )

                                record = evaluate_diagnostic(
                                    q if name == "oracle" else public(q),
                                    name,
                                    cfg,
                                    generator,
                                    counter,
                                )
                            else:
                                method = REGISTRY[name]
                                corpus.prepare(method)
                                for index_key, stats in corpus.preparation.items():
                                    prior = previously_prepared.get(index_key)
                                    if (
                                        prior
                                        and prior["representation_hash"]
                                        != stats["representation_hash"]
                                    ):
                                        raise CheckpointMismatch(
                                            "Rebuilt index differs from checkpoint"
                                        )
                                    if not prior:
                                        run["preparation"][index_key] = stats
                                record = trial(
                                    public(q),
                                    method,
                                    corpus,
                                    generator,
                                    verifier,
                                    counter,
                                    user_scope=(user_scopes or {}).get(qid),
                                    **(
                                        {
                                            "language": preview["language"],
                                            "retrieval_only": preview["retrieval_only"],
                                        }
                                        if preview
                                        else {}
                                    ),
                                )
                        except CheckpointMismatch:
                            raise
                        except Exception as exc:
                            record = dict(
                                question_id=qid,
                                method=name,
                                ranking=[],
                                context=[],
                                response=empty("system_failure"),
                                error_type=type(exc).__name__,
                                stop="preparation_or_diagnostic_failure",
                            )
                            if isinstance(exc, OSError):
                                # Preserve OS diagnostics without storing filenames,
                                # request bodies or arbitrary exception messages.
                                record["errno"] = exc.errno
                                record["winerror"] = getattr(exc, "winerror", None)
                        if record["response"]["status"] != "system_failure":
                            break
                        entry["attempts"].append(
                            dict(
                                error=record.get("error_type"),
                                operational=record.get("operational"),
                            )
                        )
                        if record.get("stop") == "budget_or_timeout":
                            break
                if preview:
                    record["runtime"] = preview
                    entry["runtime_hash"] = runtime_hash
                path = f"raw/{key}-{uuid4().hex}.json"
                save_json(record, root / path)
                entry.update(path=path, sha=digest(record))
                run["tasks"][key] = entry
                save_json(run, manifest)
                LOG.info(
                    "checkpoint",
                    extra=dict(
                        run_id=run["run_id"], task=key, completed=len(run["tasks"])
                    ),
                )
        run.update(state="complete", ended=now())
    except BaseException:
        run.update(state="interrupted", ended=now())
        raise
    finally:
        save_json(run, manifest)
    return root
