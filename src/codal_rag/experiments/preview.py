"""Admission and fixtures for the existing experiment manager. No provider configuration."""

from __future__ import annotations

from dataclasses import asdict
import json
from pathlib import Path

from codal_rag.benchmark.catalog import context_for, markdown_document, passage_document
from codal_rag.benchmark.integration import (
    FIXTURE_VERSION as VERSION,
    CODAL,
    CONTEXT,
    DERIVED,
    SUPPLIED,
    Runtime,
    Question,
    blocked_track,
    settings,
    unavailable,
    protocol,
)
from codal_rag.experiments.manager import _run
from codal_rag.experiments.registry import REGISTRY
from codal_rag.extraction.atomic import ENGLISH, SYSTEM
from codal_rag.extraction.tokens import Estimate
from codal_rag.indexing.metadata import ENGLISH_PROMPT, PROMPT
from codal_rag.pipelines.research import package_fingerprint
from codal_rag.pipelines.trial import SUPPLIED_SYSTEM, verification_prompt
from codal_rag.retrieval.sparse import terms
from codal_rag.storage.json_io import digest


def fixture(selection):
    """Small, fictional public inputs. Never accept arbitrary data labelled synthetic."""
    s = selection
    if blocked_track(s):
        raise ValueError(blocked_track(s))
    if s.split == "test":
        raise ValueError("Held-out evaluation is locked")
    if s.dataset == CODAL:
        questions = (
            Question("demo-fa-1", "درآمد شرکت نمونه در سال ۱۴۰۳ چگونه گزارش شد؟"),
            Question("demo-fa-2", "هزینه شرکت نمونه در سال ۱۴۰۳ چقدر است؟"),
        )
        doc = markdown_document(
            s,
            VERSION,
            dict(
                document_id="report-fa",
                document_version="1",
                company_id="sample",
                company="شرکت نمونه",
                symbol="نمونه",
                financial_year="1403",
                financial_period="سالانه",
            ),
            "# صورت مالی\n\n## عملکرد\n\nدرآمد ۲۰ میلیون ریال و هزینه ۱۲ میلیون ریال بود.",
        )
        return Runtime(s, VERSION, VERSION, questions, (doc,), True)
    texts = (
        (
            "NEX",
            (
                "Nexa sales were USD 12 million in 2023.",
                "",
                "Nexa reported higher freight costs.",
            ),
        ),
        (
            "ORB",
            ("Orbis sales were USD 11 million in 2023.", "Orbis opened a new depot."),
        ),
    )
    questions = (
        "Compare NEX and ORB sales in 2023.",
        "What cost changes did Nexa report in 2023?",
    )
    if s.track == SUPPLIED:
        return Runtime(
            s,
            VERSION,
            VERSION,
            tuple(Question(i, q, texts) for i, q in enumerate(questions)),
            (),
            True,
        )
    if s.track == DERIVED:
        docs = []
        for ticker, slots in texts:
            for text in slots:
                if text:
                    # Keep the synthetic namespace separate from official passage IDs.
                    key = digest([s.track, VERSION, s.split, ticker, text])
                    docs.append(
                        passage_document(
                            s, dict(passage_id=key, ticker=ticker, text=text), VERSION
                        )
                    )
        return Runtime(
            s,
            VERSION,
            VERSION,
            tuple(Question(i, q) for i, q in enumerate(questions)),
            tuple(docs),
            True,
        )
    docs = []
    for company, ticker, year, value in [
        ("Nexa", "NEX", "2023", "12"),
        ("Nexa", "NEX", "2022", "10"),
        ("Orbis", "ORB", "2023", "11"),
        ("Metro", "MTR", "2023", "8"),
    ]:
        body = (
            f"# {company} annual report\n\n## Performance\n\n"
            f"{company} reported sales of USD {value} million in {year}.\n\n"
            f"## Costs\n\n| USD million | {year} |\n| --- | --- |\n| Freight | (1.25) |"
        )
        docs.append(
            markdown_document(
                s,
                VERSION,
                dict(
                    document_id=f"{ticker}-{year}",
                    document_version="1",
                    company_id=ticker,
                    company=company,
                    symbol=ticker,
                    financial_year=year,
                    financial_period="annual",
                ),
                body,
            )
        )
    tasks = (
        Question("demo-en-1", questions[0]),
        Question("demo-en-2", "Compare Nexa sales in 2023 and 2022."),
    )
    return Runtime(s, VERSION, VERSION, tasks, tuple(docs), True)


class OfflineServices:
    """Deterministic interface doubles. Exercise refusal, verification and gap search."""

    def score(self, query, texts):
        query = set(terms(query))
        return [len(query.intersection(terms(text))) for text in texts]

    def generate_json(self, system, user):
        if system in (PROMPT, ENGLISH_PROMPT):
            return dict(
                topics=terms(user)[:3], entities=[], questions=[], implicit_relations=[]
            )
        if system == SUPPLIED_SYSTEM:
            return dict(answer="Synthetic protocol check only.")
        if system in (SYSTEM, ENGLISH):
            return dict(status="insufficient_evidence", answer="", claims=[])
        data = json.loads(user)
        query = data["question"] + (
            " sales breakdown"
            if system == verification_prompt("en")
            else " جزئیات فروش"
        )
        return dict(
            question_status="insufficient",
            claims=[],
            contradiction_information=[],
            justification="Synthetic gap",
            missing_evidence_requirements=[
                dict(
                    description="Additional context",
                    query=query,
                    category="missing_complementary",
                    section_hints=[],
                )
            ],
        )


def configuration(view, methods, retrieval_only=False):
    """Safe preview of settings, language and experiment namespace. No app secrets."""
    cfg = settings()
    if not methods or len(set(methods)) != len(methods):
        raise ValueError("Choose distinct methods")
    for name in methods:
        reason = unavailable(view, name)
        if reason:
            raise ValueError(reason)
    context = view.selection.track == SUPPLIED
    if context and retrieval_only:
        raise ValueError("Supplied context does not run retrieval")
    language = view.selection.language
    return dict(
        **view.identity(),
        supplied=context,
        retrieval_only=retrieval_only,
        phase="03",
        real_execution=False,
        scoring=False,
        config_hash=digest(protocol()),
        methods=list(methods),
        families={
            k: (
                "context"
                if k == CONTEXT
                else "exploratory"
                if k.startswith("E")
                else "primary"
            )
            for k in methods
        },
        services=dict(
            embedding=None if context else cfg.embedding,
            counter=Estimate.basis,
            reranker=None if context else cfg.reranker,
            generator=cfg.generator,
            verification=None if context else cfg.generator,
            provider_calls=0,
        ),
        prompts=dict(
            generator=digest(
                SUPPLIED_SYSTEM if context else ENGLISH if language == "en" else SYSTEM
            ),
            metadata=digest(ENGLISH_PROMPT if language == "en" else PROMPT),
            verifier=digest(verification_prompt(language)),
        ),
        budgets={
            k: getattr(cfg, k)
            for k in (
                "top_k",
                "rrf_k",
                "candidate_k",
                "chunk_tokens",
                "metadata_reserve",
                "overlap",
                "evidence_tokens",
                "input_tokens",
                "output_tokens",
                "rounds",
                "max_queries",
                "max_candidates",
                "timeout",
                "max_calls",
                "repeats",
                "seed",
            )
        },
    )


def fixture_inputs(view, tasks):
    questions = []
    for q in tasks:
        item = dict(question_id=q.original_id, question_text=q.text)
        if view.selection.track == SUPPLIED:
            item["companies"] = context_for(view, q.original_id)["companies"]
        questions.append(item)
    return questions


def preview(
    selection,
    methods,
    root,
    *,
    original_id=None,
    retrieval_only=False,
    resume=False,
    cancel=None,
):
    """Reconstruct trusted fixtures at admission. Accept no dataset files or injected services."""
    view = fixture(selection)
    cfg = settings()
    config = configuration(view, methods, retrieval_only)
    tasks = view.questions if original_id is None else (view.question(original_id),)
    questions = fixture_inputs(view, tasks)
    split_hash = digest([view.identity(), view.documents])
    spec = dict(
        settings=asdict(cfg),
        integration=config,
        official=False,
        diagnostic=False,
        user_scopes=None,
        mode="fixture",
        synthetic=True,
        methods=list(methods),
        split=selection.split,
        code=package_fingerprint(),
        dataset_version=VERSION,
        dataset_hash=digest([view.identity(), questions]),
        corpus_version=VERSION,
        corpus_hash=digest(view.documents),
        split_corpus_hash=split_hash,
        provider_hash=digest(config["services"]),
        prompts=config["prompts"],
        registry={k: REGISTRY[k].manifest(cfg) for k in methods if k in REGISTRY},
    )
    mock = OfflineServices()
    return _run(
        Path(root),
        spec,
        cfg,
        view.documents,
        questions,
        methods,
        app=None,
        generator=mock,
        verifier=mock,
        reranker=mock,
        counter=Estimate(),
        resume=resume,
        cancel=cancel,
    )


def context_preview(view, original_id):
    """Validation preflight only. No generator, prompt export or truncated fallback."""
    from codal_rag.pipelines.trial import supplied_prompt

    if view.selection.track != SUPPLIED or view.selection.split != "validation":
        raise ValueError("Requires supplied validation context")
    companies = context_for(view, original_id)["companies"]
    _, counts = supplied_prompt(
        view.question(original_id).text, companies, settings(), Estimate()
    )
    return dict(
        tokens=counts,
        slots=[len(c["blocks"]) for c in companies],
        blanks=sum(b["blank"] for c in companies for b in c["blocks"]),
        retrieval=False,
        provider_calls=0,
    )
