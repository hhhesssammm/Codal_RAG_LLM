"""Encoder selection on development documents only. No generator or judge calls."""

from dataclasses import replace, asdict
from codal_rag.benchmark.schema import validate
from codal_rag.evaluation.unified import retrieval, mean
from codal_rag.experiments.registry import REGISTRY, PROFILES
from codal_rag.retrieval.thesis import Corpus
from codal_rag.pipelines.research import package_fingerprint


def compare_encoders(data, settings, revisions, cache):
    validate(data)
    if set(revisions) != set(PROFILES) or not all(revisions.values()) or settings.smoke:
        raise ValueError("Provide both real embedding revisions")
    docs = {
        d["metadata"]["document_id"]: d
        for d in data["documents"]
        if d["metadata"]["split"] == "development"
    }
    questions = [
        q
        for q in data["questions"]
        if q["split"] == "development" and q["answerability"]
    ]
    if not docs or not questions:
        raise ValueError("Empty development split")
    models = {}
    for name, revision in revisions.items():
        plan = replace(settings, embedding=name, embedding_revision=revision)
        corpus = Corpus(list(docs.values()), plan, cache)
        scores = {}
        for arm in ("B1", "P1"):
            method = REGISTRY[arm]
            scores[arm] = {}
            for q in questions:
                ranked, _ = corpus.search(q["question_text"], method)
                row = retrieval(q, dict(ranking=ranked, context=[]), docs)
                scores[arm][q["question_id"]] = row["recall@5"]
        models[name] = dict(
            scores=scores,
            preparation=corpus.preparation,
            profile=plan.profile(),
            mean_recall_at_5=mean(mean(v.values()) for v in scores.values()),
        )
        del corpus
    best = max(m["mean_recall_at_5"] for m in models.values())
    return dict(
        version="selection/1",
        code=package_fingerprint(),
        models=models,
        eligible=[k for k, m in models.items() if m["mean_recall_at_5"] == best],
        split="development",
        n=len(questions),
        dataset_hash=data["dataset_hash"],
        settings=asdict(settings),
    )
