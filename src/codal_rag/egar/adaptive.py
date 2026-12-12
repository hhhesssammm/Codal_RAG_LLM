"""E1 verifies, E2 adds gap queries, E3 also changes finite context allocation."""

from codal_rag.verification.evidence import redundant_text
from codal_rag.verification.semantic import EvidenceSufficiencyAnalyzer, LEVELS
from codal_rag.models import EvidenceItem

GAPS = (
    "missing_numerical",
    "missing_temporal",
    "missing_complementary",
    "missing_causal",
    "missing_unit",
    "missing_document_context",
    "contradictory",
    "duplicate",
    "insufficient_diversity",
)


def key(h):
    return h["chunk"]["chunk_id"]


def prioritize(pool, new, used):
    """Reward complementary sources, rank and a cited anchor. No reference features."""
    ordered = []
    remaining = list(pool)
    seen = set()
    while remaining:

        def score(h):
            c = h["chunk"]
            fresh = any(s["block_id"] not in seen for s in c["source_spans"])
            return (
                int(fresh) * 2
                + 1 / h["rank"]
                + int(key(h) in new) * 1.5
                + int(key(h) in used) * (1 if ordered else 2)
            )

        h = max(remaining, key=score)
        ordered.append(h)
        remaining.remove(h)
        seen.update(s["block_id"] for s in h["chunk"]["source_spans"])
    return ordered


def merge(pool, additions):
    merged = list(pool)
    dropped = []
    for h in additions:
        c = h["chunk"]
        old = next(
            (
                x
                for x in merged
                if key(x) == key(h)
                or (
                    x["chunk"]["document_id"] == c["document_id"]
                    and len(c["text"]) <= len(x["chunk"]["text"])
                    and redundant_text(c["text"], x["chunk"]["text"])
                )
            ),
            None,
        )
        if old:
            dropped.append(
                dict(chunk_id=key(h), reason="duplicate", duplicate_of=key(old))
            )
        else:
            merged.append(h)
    return merged, dropped


def verify(question, result, hits, judge, documents, *, scope=None):
    extraction = {level: [] for level in LEVELS}
    extraction["insufficient_evidence"] = result["status"] != "answerable"
    for c in result["claims"]:
        extraction[c["inference_level"]].append(dict(c, claim=c["claim_text"]))
    items = []
    sources = {}
    blocks = {b["block_id"]: b for d in documents for b in d["blocks"]}
    for h in hits:
        c = h["chunk"]
        items.append(
            EvidenceItem(
                key(h),
                h["rank"],
                key(h),
                c["document_id"],
                c["text"],
                "canonical",
                c["heading_path"],
                company=c["company"],
                year=c["year"],
            )
        )
        units = [
            dict(
                source_unit_id=s["block_id"],
                text=blocks[s["block_id"]]["text"][s["start"] : s["end"]],
            )
            for s in c["source_spans"]
            if not s.get("row_id")
        ]
        sources[key(h)] = dict(
            source_units=units, source_block_ids=[u["source_unit_id"] for u in units]
        )
    review = EvidenceSufficiencyAnalyzer(judge).analyze(
        question, extraction, items, sources=sources, scope=scope
    )
    approved = []
    for a in review.claims:
        c = extraction[a.inference_level][a.claim_index]
        if a.sufficiency_status == "sufficient" and not c["issues"]:
            approved.append(
                dict(
                    c,
                    validation_status=a.validation_status,
                    evidence_sufficiency="sufficient",
                )
            )
    if review.sufficiency_status == "contradictory":
        approved = []
    if approved:
        status = (
            "answerable"
            if len(approved) == len(result["claims"])
            and review.sufficiency_status == "sufficient"
            else "partially_answerable"
        )
    else:
        status = {
            "contradictory": "contradictory_evidence",
            "insufficient": "insufficient_evidence",
        }.get(review.sufficiency_status, "unverifiable")
        if result["status"] == "ambiguous_query":
            status = "ambiguous_query"
    answer = dict(
        status=status,
        claims=approved,
        answer=" ".join(c["claim_text"] for c in approved),
    )
    for gap in review.missing_evidence_requirements:
        if gap.get("category") not in GAPS:
            gap["category"] = "unclassified"
    return answer, review.to_dict()
