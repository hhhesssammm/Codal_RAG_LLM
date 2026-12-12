# Evaluation protocol

## Thesis evaluation v4.0

Use `score` on a completed run. The two primary endpoints are macro Evidence Recall@5 and macro evidence-supported claim F1 for answerable questions. Compare P2 minus B2. Preserve package, model, conversion, prompt and dataset versions alongside each report.

### Evidence

For each gold interval, restrict retrieved intervals to identical document, revision, block and applicable table, row and column identities. Intersect their ranges with the target and merge them. A gap of even one character means the span is incomplete. A single correct cell can be recovered across several chunks. For every sufficient set, compute the fraction of span IDs fully covered by the first K hits. Take the maximum across valid alternatives for K=5 and 10. A complete-set indicator requires at least one fully covered set. Repeat on the actual serialized context. Only an original span can contribute. A method-specific chunk ID has no standing as a gold location.

Precision@K counts hits intersecting at least one gold span divided by K. Reciprocal rank uses the first intersection. Document and period accuracy are hit fractions using the union of eligible documents or report periods. Incorrect rates use the same denominator. Oracle and closed-book answers have no retrieval metrics.

### Independent atomic decisions

- Deterministic mode checks registered text forms and source ranges as a **proxy**. It cannot certify semantic correctness or sufficiency.
- Human mode checks a blinded packet with a decision, source rationale and independent reviewer ID per assignment. Keep the mapping private. Missing decisions are missing observations.
- LLM mode uses a separate, versioned prompt with reference claims and cited texts. It evaluates one prediction per call. Explicitly record model/version and inspect reasons. The model's opinion remains provisional.
- Hybrid uses a human review for a task when available and model review for remaining tasks. The combination rule and per-task basis are exported. Do not pool standalone human and model reports. Assess disagreement on common independent judgments. The paired helper reverses answer order, reports order sensitivity and withholds the producer name.

A semantic match reserves at most one gold ID. Supported matches take priority over unsupported duplicates. Claim F1 counts semantic matches. Grounded TP also requires adequate support, coverage of a sufficient evidence path, correct citations, complementarity where required and no failed numerical or deterministic checks. FP equals output count minus TP. FN equals reference count minus TP. Grounded F1 is twice TP divided by the sum of prediction and reference counts. Empty answerable outputs receive zero. An attempted answerable preparation, retrieval or provider failure with no assessable output contributes zero precision, recall and F1 to both claim families. Count system failures independently. An available pre-failure retrieval ranking is still measurable. Controls contribute to abstention, never to answerable-only averages. Empty budget-limited contexts cannot earn correct abstention.

Inference-level correctness is separate. Report level-wise grounded recall against gold levels, independent multi-label counts, matched numerical correctness, supported citations and abstention. Contradiction detection requires explicit contradictory labels. Inspect operational traces for model calls, failed attempts, indexing and embedding, reranking workload, retrieval, generation, verification, latency, input components, output tokens and cost. Numerical operations are documented in [financial validation](financial-validation.md).

### Statistical policy

Average available repeats inside each question before macro averaging. Preserve the task rows and number missing alongside defined observations. For primary answer metrics, `ineligible` identifies controls. `n` counts defined observations, `zeros` their zero values, `missing` absent eligible values and `companies` represented clusters. Inspect repeat and question denominators separately. Report residual imbalance across repetitions. For paired contrasts retain jointly observed questions and resample companies with replacement 10,000 times, preserving each company's full paired question cluster. Report the unstandardized right-minus-left mean effect, percentile 95% interval, effective counts and per-company means. With fewer than two clusters no interval is reported. The 15 planned test companies limit precision.

Both primary endpoints are reported together with pointwise intervals. No familywise significance claim or post-hoc winner selection is authorized by this protocol. All other contrasts, EGAR, industry, task and inference breakdowns are exploratory. Register any subsequent multiplicity-adjusted tests before reading test outcomes. Estimate nominal Krippendorff alpha only on independent pre-adjudication ratings. Use one nominal level variable and one binary variable per label. Undefined chance disagreement stays null.

### Registration and missing observations

Before any proposal Test execution follow [the study procedure](codalbench-guide.md). The gate checks an approved paired conversion report, selection on the development split, an exact tokenization configuration and the recorded settings, code, environment, prompts and evaluation basis. Only the current registration for all nine arms can yield an official report. E arms and diagnostics remain separate. A registered deterministic proxy still needs explicit scientific justification. The `official` flag describes run eligibility, not human validation.

|Case|Answer metric treatment|Other observations|
|---|---|---|
|Attempted answerable with no claims, including abstention or exhausted context|Zero claim precision, recall and F1, also grounded|Use the actual stop reason. Only system errors count as system failures|
|Failure after retrieval|Zero for no answer|Keep the observed retrieval metrics. Absent rankings stay unavailable|
|Control|Outside the answerable F1 denominator|Separate correct abstention and false answer rates. Failure earns no abstention credit|
|Cancelled or unstarted repeat|Missing|`score --partial` shows `observed=false` and `missing_observations` for unrun tasks. Incomplete runs cannot become official|
|Human decisions missing for assessable claims|Missing in human mode|Do not infer correctness or silently substitute a model. Review the declared basis before reporting|

Report available repeat means, inspect incomplete pairs and record exclusions. An unattempted row is never imputed as success or failure. Inspect missing retrieval counts even in a completed run. Scoring historical evaluation `3.1` keeps its null answer scores on system failures. Keep versions separate.

### Independent agreement before adjudication

For a nominal variable, let m be the number of observed ratings on a unit, and nᵢ its count in category i. Each unit with m ≥ 2 contributes nᵢ(nⱼ − 1[i=j])/(m − 1) to coincidence Oᵢⱼ. With marginal counts Nᵢ and total N, the off-diagonal observed sum is divided by the expected sum Σᵢ Nᵢ(N − Nᵢ)/(N − 1). Subtract that ratio from 1. The shared normalization by N cancels. See [Krippendorff, Computing Krippendorff’s Alpha-Reliability](https://www.asc.upenn.edu/sites/default/files/2021-03/Computing%20Krippendorff%27s%20Alpha-Reliability.pdf).

For AB and AB, observed disagreement is 4 and expected disagreement is 8/3 in these units, giving −0.5. The previous grouped formula gave the same result. Version 4 exposes the matrix, uses exact fractions internally and guards duplicate rater IDs. Use lists of pairs when importing votes to detect repeated IDs before any dictionary conversion. `no_pairs` and `zero_expected_disagreement` both produce null. Report `n_units` and `n_ratings` for pairable data, `total_units`, `total_votes`, `n_raters`, `missing` and `excluded_units`. Supply explicit null slots for assigned but absent votes. See [the panel procedure](ground-truth-schema.md).

`paired()` evaluates both orders under one judge and revision. It withholds producer identity, checks winners and reasons, records prompt hash and order sensitivity, and cannot establish expert agreement by itself.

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
