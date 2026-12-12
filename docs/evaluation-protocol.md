# Evaluation protocol

## Thesis evaluation v3

Use `score` on a completed run. The two primary endpoints are macro Evidence Recall@5 and macro evidence-supported claim F1 for answerable questions. Compare P2 minus B2. Preserve package, model, conversion, prompt and dataset versions alongside each report.

### Evidence

For each gold interval, restrict retrieved intervals to identical document, revision, block and applicable table, row and column identities. Intersect their ranges with the target and merge them. A gap of even one character means the span is incomplete. A single correct cell can be recovered across several chunks. For every sufficient set, compute the fraction of span IDs fully covered by the first K hits. Take the maximum across valid alternatives for K=5 and 10. A complete-set indicator requires at least one fully covered set. Repeat on the actual serialized context. Only an original span can contribute. A method-specific chunk ID has no standing as a gold location.

Precision@K counts hits intersecting at least one gold span divided by K. Reciprocal rank uses the first intersection. Document and period accuracy are hit fractions using the union of eligible documents or report periods. Incorrect rates use the same denominator. Oracle and closed-book answers have no retrieval metrics.

### Independent atomic decisions

- Deterministic mode checks registered text forms and source ranges as a **proxy**. It cannot certify semantic correctness or sufficiency.
- Human mode checks a blinded packet with a decision, source rationale and independent reviewer ID per assignment. Keep the mapping private. Missing decisions are missing observations.
- LLM mode uses a separate, versioned prompt with reference claims and cited texts. It evaluates one prediction per call. Explicitly record model/version and inspect reasons. The model's opinion remains provisional.
- Hybrid uses a human review for a task when available and model review for remaining tasks. The combination rule and per-task basis are exported. Do not pool standalone human and model reports. Assess disagreement on common independent judgments. The paired helper reverses answer order, reports order sensitivity and withholds the producer name.

A semantic match reserves at most one gold ID. Supported matches take priority over unsupported duplicates. Claim F1 counts semantic matches. Grounded TP also requires adequate support, coverage of a sufficient evidence path, correct citations, complementarity where required and no failed numerical or deterministic checks. FP equals output count minus TP. FN equals reference count minus TP. Grounded F1 is twice TP divided by the sum of prediction and reference counts. Empty answerable outputs receive zero. System failures have their own rate and missing answer scores. An available pre-failure retrieval ranking is still measurable. Controls contribute to abstention, never to answerable-only averages. Empty budget-limited contexts cannot earn correct abstention.

Inference-level correctness is separate. Report level-wise grounded recall against gold levels, independent multi-label counts, matched numerical correctness, supported citations and abstention. Contradiction detection requires explicit contradictory labels. Inspect operational traces for model calls, failed attempts, indexing and embedding, reranking workload, retrieval, generation, verification, latency, input components, output tokens and cost. Numerical operations are documented in [financial validation](financial-validation.md).

### Statistical policy

Average available repeats inside each question before macro averaging. Preserve the task rows and number missing alongside defined observations. A missing count can include ineligible questions such as controls. Inspect row answerability and errors separately. Report residual imbalance across repetitions. For paired contrasts retain jointly observed questions and resample companies with replacement 10,000 times, preserving each company's full paired question cluster. Report the unstandardized right-minus-left mean effect, percentile 95% interval, effective counts and per-company means. With fewer than two clusters no interval is reported. The 15 planned test companies limit precision.

Both primary endpoints are reported together with pointwise intervals. No familywise significance claim or post-hoc winner selection is authorized by this protocol. All other contrasts, EGAR, industry, task and inference breakdowns are exploratory. Register any subsequent multiplicity-adjusted tests before reading test outcomes. Estimate nominal Krippendorff alpha only on independent pre-adjudication ratings. Use one nominal level variable and one binary variable per label. Undefined chance disagreement stays null.

## Legacy metrics and compatibility

This section describes the **legacy evaluator**. The approved 260-question
CodalBench contracts, exact passage coverage, independent claim adjudication and
10,000-sample paired company bootstrap are implemented separately; see [EGAR](egar.md).
Use `research-evaluate` for adaptive runs. Historical lexical/similarity metrics
are not silently redefined as factual correctness.

The runner restores Demo's per-question comparison and aggregation. The question type selects the Explicit, Implicit, or Latent claims used for answer/grounding metrics. Both methods use the same question, gold annotations, retrieval depth, and thresholds. This is an evaluation mechanism, not evidence of a quality improvement.

## Retrieval relevance and metrics

Text normalization and lexical relevance retain Demo's definitions. Matching uses substring, gold-token recall, and SequenceMatcher, taking the maximum; threshold defaults to 0.70. These are heuristic matches, not human relevance judgments. A nonempty gold document ID must match the retrieved document ID; anonymous or wrong-document chunks cannot earn credit.

| Metric | Definition |
| --- | --- |
| Precision@K | Relevant returned chunks in top K / `max(min(K, number of returned hits), 1)` |
| Recall@K | Distinct gold evidence items matched in top K / number of gold items |
| Per-question reciprocal rank | 1 / first relevant rank within top K, or 0 |
| MRR | Mean of per-question reciprocal ranks |
| Evidence Hit Rate | Mean of the indicator that any gold item was matched |

The available-results Precision denominator deliberately preserves Demo (some benchmarks divide by K even when fewer hits exist). Results should not be compared against those conventions without recomputing. Missing gold evidence yields `null` retrieval metrics and is excluded from means. The report retains match details and gold counts.

## Answer and grounding metrics

| Metric | Interpretation |
| --- | --- |
| Lexical answer correctness | Maximum multiset token F1 between expected answer and any claim in the question's level |
| Answer accuracy | Fraction whose lexical correctness is at least 0.60 |
| Semantic answer correctness | Maximum embedding cosine similarity against candidate claims, when enabled |
| Semantic accuracy | Fraction whose similarity is at least 0.70, excluding unavailable values |
| Citation Faithfulness | Fraction of claims with a nonempty list of entirely valid evidence IDs; structural validity only |
| Semantic Faithfulness | Fraction with cited-evidence similarity at least 0.50; a similarity proxy, not factual entailment |

The historical field names `supported_claims` and `semantic_faithfulness` are retained for report compatibility. They must **not** be described as factual support judgments. A contradiction can still have high embedding similarity. Human/NLI entailment assessment remains separate and is not implemented or implied.

Citation validity is intentionally stricter than Demo: a mixture of valid and fabricated IDs does not pass. The extraction pipeline already rejects such claims, but standalone evaluation must not over-credit imported outputs. Saved evidence text and chunk/document identity are checked against retrieval artifacts before scoring. Latent validation enforces distinct IDs; it does not assert that two overlapping chunks are independent sources.

No candidate claims means zero lexical score and, when the semantic evaluator is enabled, zero semantic answer score. Valid negative cosine scores remain negative rather than being mislabeled as unavailable. Disabled/unavailable semantic models yield `null` with the reason recorded; the default suite never downloads them. Enable real semantic evaluation explicitly through `evaluation.semantic_enabled` / `CODAL_EVALUATION_SEMANTIC_ENABLED`.

Aggregates are macro means over available question metrics, plus Explicit/Implicit/Latent groups. Per-question results remain available for auditing; inspect sample counts and annotation coverage alongside means. The default template contains 20/15/15 questions as in Demo, but no invented financial dataset or benchmark scores are supplied.
