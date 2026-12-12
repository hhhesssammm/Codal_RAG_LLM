"""Explicit diagnostic entry points. Never invoked by the retrieval registry."""

from codal_rag.evaluation.unified import alternatives
from codal_rag.extraction.atomic import parse, SYSTEM
from codal_rag.extraction.context import pack
from codal_rag.experiments.registry import Method
from codal_rag.pipelines.trial import Calls


def diagnostic(question, method, cfg, client, counter):
    if method not in ("oracle", "llm_only"):
        raise ValueError("Diagnostics only")
    hits = []
    prompt = SYSTEM
    if method == "oracle":
        groups = alternatives(question)
        if not groups:
            raise ValueError("Oracle requires reference evidence")
        for i, s in enumerate(groups[0], 1):
            hits.append(
                dict(
                    rank=i,
                    chunk=dict(
                        chunk_id=s["evidence_id"],
                        text=s["text"],
                        source_spans=[s],
                        document_id=s["document_id"],
                        document_version=s["document_version"],
                        heading_path=[],
                    ),
                )
            )
    else:
        prompt += "\\nClosed-book diagnostic. Use internal knowledge only, give empty evidence_ids, or abstain."
    query = question["question_text"]
    context, dropped, user, counts = pack(
        query, hits, Method(method), cfg, counter, prompt
    )
    if dropped:
        raise ValueError("Oracle sufficient set exceeds fixed budget")
    calls = Calls(cfg, counter)
    raw = calls.invoke(client, prompt, user, "generation")
    response = parse(raw, context, closed_book=method == "llm_only")
    return dict(
        question_id=question["question_id"],
        method=method,
        diagnostic=True,
        ranking=[],
        context=context,
        tokens=counts,
        response=response,
        raw=raw,
        operational=calls.metrics(),
    )
