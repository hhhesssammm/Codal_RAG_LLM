"""Shared serialization and packing for all operating arms."""

import json
from codal_rag.extraction.atomic import SYSTEM
from codal_rag.extraction.tokens import measure
from codal_rag.indexing.metadata import structural


def render(question, hits, method, counter, system=SYSTEM):
    items = []
    for hit in hits:
        c = hit["chunk"]
        item = dict(id=c["chunk_id"], text=c["text"])
        if method.metadata == "structural":
            item["context_only"] = structural(c, method.heading)
        items.append(item)
    body = json.dumps(items, ensure_ascii=False)
    prompt = json.dumps({"question": question, "evidence": items}, ensure_ascii=False)
    counts = measure(
        counter,
        system,
        question,
        "\n".join(i["text"] for i in items),
        "\n".join(i.get("context_only", "") for i in items),
        prompt,
    )
    counts["packed_tokens"] = counter(body) if items else 0
    return prompt, counts


def pack(question, pool, method, cfg, counter, system=SYSTEM):
    chosen, dropped = [], []
    for h in pool:
        _, counts = render(question, chosen + [h], method, counter, system)
        reason = None
        if len(chosen) >= cfg.top_k:
            reason = "chunk_limit"
        elif counts["packed_tokens"] > cfg.evidence_tokens:
            reason = "evidence_budget"
        elif counts["total_input_tokens"] > cfg.input_tokens:
            reason = "input_budget"
        if reason:
            dropped.append(dict(chunk_id=h["chunk"]["chunk_id"], reason=reason))
        else:
            chosen.append(h)
    prompt, counts = render(question, chosen, method, counter, system)
    if counts["total_input_tokens"] > cfg.input_tokens:
        raise ValueError("Question exceeds model input budget")
    return chosen, dropped, prompt, counts
