"""CodalBench v3 independent, claim-level and position-only metrics."""

from itertools import product
from math import prod
from codal_rag.evaluation.spans import covers, intervals, complete
from codal_rag.benchmark.schema import LEVELS
from codal_rag.financial.calculation import number
from codal_rag.retrieval.scope import canonical
from codal_rag.storage.json_io import digest


def alternatives(q):
    explicit = q.get("gold_evidence_sets", []) + q.get("alternative_evidence_sets", [])
    if explicit:
        return explicit
    groups = [g["evidence_sets"] for g in q["gold_claims"]]
    if not groups:
        return []
    if prod(map(len, groups)) > 10000:
        raise ValueError(
            "List sufficient question-level sets explicitly for large products"
        )
    return [
        list({s["evidence_id"]: s for group in path for s in group}.values())
        for path in product(*groups)
    ]


def mean(values):
    defined = [float(x) for x in values if x is not None]
    return sum(defined) / len(defined) if defined else None


def retrieval(q, record, docs):
    groups = alternatives(q)
    if not groups:
        return {}
    hits = record["ranking"]
    context = record["context"]
    flat = [s for group in groups for s in group]

    def recall(pool):
        return max(sum(covers(g, pool) for g in group) / len(group) for group in groups)

    valid = {(s["document_id"], s["document_version"]) for s in flat}
    periods = {docs[d]["metadata"]["financial_period"] for d, _ in valid}
    correct = [
        (h["chunk"]["document_id"], h["chunk"]["document_version"]) in valid
        for h in hits
    ]
    period = [h["chunk"]["financial_period"] in periods for h in hits]
    relevant = [any(any(intervals(g, [h])) for g in flat) for h in hits]
    return {
        "recall@5": recall(hits[:5]),
        "recall@10": recall(hits[:10]),
        "precision@5": sum(relevant[:5]) / 5,
        "precision@10": sum(relevant[:10]) / 10,
        "mrr": next((1 / i for i, r in enumerate(relevant, 1) if r), 0.0),
        "complete@5": float(complete(groups, hits[:5])),
        "complete@10": float(complete(groups, hits[:10])),
        "final_context_coverage": recall(context),
        "final_complete": float(complete(groups, context)),
        "document_accuracy": mean(correct),
        "period_accuracy": mean(period),
        "incorrect_document_rate": mean([not x for x in correct]),
        "incorrect_period_rate": mean([not x for x in period]),
    }


def numeric(g, p, q, cited=()):
    if "financial_policy" in g:
        from codal_rag.financial.policy import compare_prediction

        return compare_prediction(g, p, cited)
    if g.get("numeric") is True:
        raise ValueError("Numerical claim missing financial policy")
    # Read-only v3 compatibility path.
    reference = g.get("numerical_ground_truth")
    if reference is None and len(q["gold_claims"]) == 1:
        reference = q.get("numerical_ground_truth")
    if reference is None:
        return None
    calc = p.get("calculation")
    if not calc or not p.get("calculation_check"):
        return False
    unit = g.get("expected_units", q.get("expected_units"))
    period = g.get("expected_financial_period", q.get("expected_financial_period"))
    operation = g.get("expected_calculation", q.get("expected_calculation"))
    return (
        abs(number(str(reference)) - number(str(calc["result"]))) <= number("0.01")
        and canonical(unit) == canonical(calc["result_unit"])
        and canonical(period) == canonical(calc["operands"][0]["period"])
        and (not operation or operation == calc["operation"])
    )


def score(q, record, docs, mode="deterministic", judgment=None, *, legacy=False):
    if mode not in ("deterministic", "human", "llm", "hybrid"):
        raise ValueError("Unknown basis")
    response = record["response"]
    pred = response["claims"]
    gold = {g["claim_id"]: g for g in q["gold_claims"]}
    ctx = {h["chunk"]["chunk_id"]: h for h in record["context"]}
    failed = response["status"] == "system_failure"
    metrics = {
        k: v
        for k, v in record.get("operational", {}).items()
        if v is None or type(v) in (float, int)
    }
    for k in ("retrieval_seconds", "reranking_seconds", "rerank_pairs"):
        metrics[k] = record.get("retrieval", {}).get(k)
    metrics.update(
        system_failure_rate=float(failed),
        correct_abstention_rate=None,
        false_abstention_rate=None,
        contradiction_detection=None,
        claim_f1=None,
        grounded_claim_f1=None,
        numerical_accuracy=None,
        unsupported_claim_rate=None,
    )
    if not legacy:
        metrics["false_answer_rate"] = None
        if not q["answerability"]:
            metrics["correct_abstention_rate"] = float(
                not failed
                and not pred
                and response["status"] == "insufficient_evidence"
                and record.get("stop") != "context_budget"
            )
            metrics["false_answer_rate"] = float(bool(pred) and not failed)
        elif failed and not pred:
            metrics.update(
                claim_precision=0.0,
                claim_recall=0.0,
                claim_f1=0.0,
                grounded_precision=0.0,
                grounded_recall=0.0,
                grounded_claim_f1=0.0,
            )
    if failed and (
        (not record.get("ranking") and (legacy or "retrieval" not in record))
        or record.get("method") in ("oracle", "llm_only")
    ):
        return metrics, []
    if record.get("method") not in ("oracle", "llm_only"):
        metrics.update(retrieval(q, record, docs))
    if failed:
        return metrics, []
    if q["answerability"]:
        metrics["false_abstention_rate"] = float(
            not pred and record.get("stop") != "context_budget"
        )
    elif record.get("stop") != "context_budget":
        metrics["correct_abstention_rate"] = float(
            not pred and response["status"] == "insufficient_evidence"
        )
    if "contradictory" in q:
        metrics["contradiction_detection"] = float(
            (response["status"] == "contradictory_evidence") == q["contradictory"]
        )
    if mode != "deterministic" and pred:
        if judgment is None:
            return metrics, []
        if judgment["artifact_hash"] != digest(record) or set(judgment["claims"]) != {
            p["claim_id"] for p in pred
        }:
            raise ValueError("Mismatched or incomplete adjudication")
        if mode == "human" and (
            not isinstance(judgment.get("reviewer_id"), str)
            or not judgment["reviewer_id"].strip()
            or judgment.get("judge")
        ):
            raise ValueError("Human reviewer required")
        if mode in ("llm", "hybrid") and not judgment.get("judge"):
            raise ValueError("Judge identity required")
    rows = []
    for p in pred:
        ids = p["evidence_ids"]
        cited = [ctx[i] for i in ids if i in ctx]
        valid = bool(ids) and len(cited) == len(ids)
        if mode == "deterministic":
            gid = next(
                (
                    k
                    for k, g in gold.items()
                    if canonical(p["claim_text"])
                    in {
                        canonical(t)
                        for t in [g["claim_text"]]
                        + g.get("acceptable_answer_variants", [])
                    }
                ),
                None,
            )
            j = dict(
                semantic_correct=gid is not None,
                evidence_support=True,
                citation_correct=True,
                complementary=True,
                reason="exact registered form / canonical position proxy",
            )
        else:
            j = judgment["claims"][p["claim_id"]]
            gid = j.get("gold_claim_id")
            if any(
                type(j.get(k)) is not bool
                for k in (
                    "semantic_correct",
                    "evidence_support",
                    "citation_correct",
                    "complementary",
                )
            ) or not j.get("reason"):
                raise ValueError("Incomplete independent decision")
            if j["semantic_correct"] and gid not in gold:
                raise ValueError("Unknown gold claim")
        g = gold.get(gid)
        sets = g["evidence_sets"] if g else []
        aligned = valid and complete(sets, cited)
        citations = bool(
            valid
            and j["citation_correct"]
            and all(
                any(any(intervals(s, [h])) for group in sets for s in group)
                for h in cited
            )
        )
        comp = (
            bool(j["complementary"] and aligned)
            if g and g["inference_level"] == "latent"
            else None
        )
        num = numeric(g, p, q, cited) if g else None
        if mode != "deterministic" and j.get("numerical_correct") is False:
            num = False
        semantic = bool(g and j["semantic_correct"])
        support = bool(
            aligned
            and j["evidence_support"]
            and comp is not False
            and not p.get("issues")
        )
        rows.append(
            dict(
                prediction_id=p["claim_id"],
                gold_claim_id=gid,
                semantic_correct=semantic,
                evidence_support=support,
                citation_correct=citations,
                citation_complete=aligned,
                inference_level_correct=(p["inference_level"] == g["inference_level"])
                if semantic
                else None,
                numerical_correct=num,
                complementary=comp,
                conceptual_label_correct=set(p["conceptual_labels"])
                == set(g["conceptual_labels"])
                if g
                else False,
                grounded=semantic and support and citations and num is not False,
                reason=j["reason"],
                matched=False,
            )
        )
    used = set()
    # Prefer supported matches before reserving an ID for an unsupported duplicate.
    for row in sorted(rows, key=lambda r: not r["grounded"]):
        gid = row["gold_claim_id"]
        if row["semantic_correct"] and gid not in used:
            row["matched"] = True
            used.add(gid)
        else:
            row["grounded"] = False
    tp = sum(r["grounded"] for r in rows)
    n, m = len(pred), len(gold)
    metrics.update(
        citation_correctness=mean(r["citation_correct"] for r in rows),
        citation_completeness=mean(r["citation_complete"] for r in rows),
        semantic_correctness=mean(r["semantic_correct"] for r in rows),
        unsupported_claim_rate=mean(not r["evidence_support"] for r in rows),
        inference_level_accuracy=mean(
            r["inference_level_correct"] for r in rows if r["matched"]
        ),
        complementary_validity=mean(r["complementary"] for r in rows if r["matched"]),
        numerical_accuracy=mean(r["numerical_correct"] for r in rows if r["matched"]),
        numerical_error_rate=mean(
            not r["numerical_correct"]
            for r in rows
            if r["matched"] and r["numerical_correct"] is not None
        ),
    )
    if m:
        metrics.update(
            claim_precision=len(used) / max(n, 1),
            claim_recall=len(used) / m,
            claim_f1=2 * len(used) / (n + m),
            grounded_precision=tp / max(n, 1),
            grounded_recall=tp / m,
            grounded_claim_f1=2 * tp / (n + m),
        )
        a = sum(len(p["conceptual_labels"]) for p in pred)
        b = sum(len(g["conceptual_labels"]) for g in gold.values())
        t = sum(
            len(
                set(p["conceptual_labels"])
                & set(gold[r["gold_claim_id"]]["conceptual_labels"])
            )
            for p, r in zip(pred, rows)
            if r["matched"]
        )
        metrics.update(
            label_precision=t / a if a else None,
            label_recall=t / b if b else None,
            label_f1=2 * t / (a + b) if a + b else None,
        )
        for level in LEVELS:
            expected = {k for k, g in gold.items() if g["inference_level"] == level}
            metrics[level + "_grounded_recall"] = (
                sum(r["grounded"] and r["gold_claim_id"] in expected for r in rows)
                / len(expected)
                if expected
                else None
            )
    return metrics, rows


def standard_scores(
    selection,
    reference,
    record,
    *,
    metrics,
    config,
    adapted=None,
    decision=None,
    semantic=None,
):
    """Sidecar scores for a single saved trial. Do not modify the frozen v4 claim basis."""
    from codal_rag.benchmark.integration import SUPPLIED, SHARED, DERIVED
    from codal_rag.evaluation.standard import amount, answer_metrics, normalize
    from codal_rag.evaluation.retrieval import verified_ranking
    from codal_rag.evaluation.official import financebench_label, FL_DISABLED

    track = selection.track
    levels = {SUPPLIED: (), SHARED: ("document", "span"), DERIVED: ("passage",)}.get(
        track, ("document", "passage", "span")
    )
    values = dict.fromkeys(metrics)
    states = {}
    reasons = {}
    response = record["response"] if record is not None else {}
    status = response.get("status")
    if record is None:
        observation = "missing"
    elif status == "system_failure":
        observation = "failed"
    elif status == "not_generated":
        observation = "not_generated"
    elif status in ("insufficient_evidence", "unverifiable"):
        observation = "abstained"
    elif not status or type(response.get("answer")) is not str:
        raise ValueError("Invalid prediction")
    else:
        observation = "observed"
    answer = reference.get("answer")
    text = response.get("answer")
    long_form = track in (SUPPLIED, DERIVED)
    lexical = None
    rankings = {}

    def compute(name):
        nonlocal lexical
        group, _, field = name.partition(".")
        retrieval = group in ("document", "passage", "span")
        if (
            (retrieval and group not in levels)
            or (group == "fl" and track != SUPPLIED)
            or (group == "fb" and track != SHARED)
        ):
            return None, "inapplicable", "wrong_track"
        if not reference.get("answerable", True):
            return None, "inapplicable", "unanswerable_control"
        if group == "fl" and field in FL_DISABLED:
            return None, "unavailable", "execution_disabled"
        if name == "sentence_cosine" and semantic is None:
            return None, "unavailable", "local_encoder_disabled"
        if name == "rougeLsum" and (
            not long_form
            or (answer and len([x for x in answer.splitlines() if x.strip()]) < 2)
        ):
            return None, "inapplicable", "no_segmented_summary"
        if name == "amount_match" and answer and amount(answer) is None:
            return None, "inapplicable", "non_scalar_reference"
        if retrieval:
            qrels = reference.get("relevance", {}).get(group)
            if (
                not qrels
                or qrels.get("verified") is not True
                or qrels.get("complete") is not True
                or not qrels.get("items")
            ):
                return None, "unavailable", "no_complete_verified_relevance"
        if observation in {"missing", "failed"}:
            return None, observation, "prediction_" + observation
        if retrieval:
            if group not in rankings:
                rankings[group] = verified_ranking(
                    record.get("ranking"), qrels, group, config["cutoffs"]
                )
            if rankings[group] is None:
                return None, "unavailable", "no_ranking"
            return rankings[group][field], "scored", None
        if observation == "not_generated":
            return (
                None,
                "inapplicable"
                if record.get("stop") == "retrieval_only"
                else "unavailable",
                "no_generation",
            )
        if group == "fb":
            value = financebench_label(record, decision)[field]
            if value is None:
                return None, "unavailable", "independent_label_required"
            return value, "scored", None
        if group == "fl":
            if adapted is None:
                return None, "unavailable", "no_id_aligned_annotation"
            if adapted["id"] != record["question_id"]:
                raise ValueError("Wrong adapted score ID")
            value = adapted["metrics"][field]
            if value is None:
                return None, "unavailable", adapted["reasons"][field]
            return value, "scored", None
        if not answer or not normalize(answer):
            return None, "unavailable", "missing_text_reference"
        if name == "amount_match":
            return float(amount(answer) == amount(text)), "scored", None
        if name == "sentence_cosine":
            value = semantic.untruncated_similarity(answer, text)
            if value is None:
                return None, "unavailable", "empty_or_over_limit_or_missing_encoder"
            return value, "scored", None
        if lexical is None:
            lexical = answer_metrics(answer, text, long_form=long_form)
        return lexical[name], "scored", None

    for name in metrics:
        value, state, reason = compute(name)
        values[name] = value
        states[name] = state
        if reason:
            reasons[name] = reason
    return dict(observation=observation, metrics=values, states=states, reasons=reasons)
