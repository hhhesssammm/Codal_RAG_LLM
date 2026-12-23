# Phase 04 · Standard and benchmark evaluation

**Engineering scope only.** `benchmark rescore` evaluates immutable synthetic predictions. Real scoring, model-based judging, generated-code execution and held-out runs remain disabled. No metric in this report establishes financial correctness, attribution, entailment or method superiority by itself.

## Windows verification

Use the existing Python 3.12 environment. The lock adds only `snowballstemmer==3.2.1`. The optional semantic model is unnecessary for offline checks.

```powershell
git fetch origin
git switch feat/external-phase-04-evaluation-metrics
git status --short --branch
git rev-parse HEAD
git merge-base --is-ancestor 17a3675c49ab69aa7ab1a192eaa0ee5719ead442 HEAD
if ($LASTEXITCODE -ne 0) { throw "Unexpected baseline" }
$py = ".\.venv\Scripts\python.exe"
$env:PYTHONUTF8 = "1"
$env:PYTHONNOUSERSITE = "1"
$env:HF_HUB_OFFLINE = "1"
$env:OMP_NUM_THREADS = "1"
& $py -m pip install -r requirements/research.lock -e .
& $py -m pip check
& $py -m ruff check .
& $py -X warn_default_encoding -m pytest -q -W error::EncodingWarning -W error::pytest.PytestUnraisableExceptionWarning
& $py -m codal_rag benchmark metrics
& $py -m streamlit run apps/streamlit_app.py --server.address=127.0.0.1 --browser.gatherUsageStats=false
```

Open **ارزیابی پژوهشی → معیارهای بنچمارک**. Choose a fixture and click **ساخت اجرای مصنوعی** once. The existing offline manager writes a new run under `benchmark-previews` inside the configured data directory. Changing the saved run, method, zero-based repetition or metrics only reads checkpoints. Inspect per-question reasons, coverage, definitions and both downloads. Try the supplied and derived FinLFQA examples and verify the different retrieval eligibility. No key is required. See [startup and private environment options](external-integration.md).

### Independent CLI rescoring

The two `preview` commands below create synthetic predictions. Omit them on replay and supply the original folders. A fresh `evaluation-*` directory is created for each export.

```powershell
$root = Join-Path $env:LOCALAPPDATA ("CodalResearch\phase04\" + [guid]::NewGuid().ToString("N"))
& $py -m codal_rag benchmark preview --dataset financebench --track financebench.shared --split OPEN_SOURCE --corpus notebook84 --methods B2 P2 A1 E3 --runs "$root\shared"
& $py -m codal_rag benchmark preview --dataset finlfqa --track finlfqa.supplied-context --split validation --methods supplied-context --runs "$root\supplied"
& $py -m codal_rag benchmark rescore --runs "$root\shared" --output "$root\reports" --method P2 --repeat 0 --metrics token_f1 document.recall@5 span.ndcg@5 fb.correct
& $py -m codal_rag benchmark rescore --runs "$root\supplied" --output "$root\reports" --metrics exact_match rougeL rougeLsum fl.rougeL_stemmed fl.evidence_f1 fl.bertscore
```

Omit filters for the full applicability report. An existing native **synthetic v4 CodalBench** smoke run accepts `--snapshot FILE` with the matching validated snapshot. Only custom development runs with injected fixtures qualify. The original `score` path, v4 claim basis, evaluation freeze and paired thesis comparisons are unchanged.

To bind already recorded private information, `--annotations FILE` accepts a JSON array with one object per observed task. Each object has `task`, `artifact_hash` equal to the row's `prediction_hash`, and `fields`. FinanceBench requires `basis` set to `human`, a reviewer ID in `reviewer_id` and one `label`. Only use actual independent judgments. FinLFQA supplied context accepts pre-extracted `numbers`, `evidence` as ticker-to-index-list mappings and `knowledge` strings in a list. A missing field and an explicit empty extraction have different meanings. Duplicate, unknown, unbound, replacement or executable fields are rejected. This interface cannot authenticate a reviewer's identity. The application does not infer a review from a model status.

## Metric and denominator contract

[Versioned YAML](../src/codal_rag/evaluation/metrics.yaml) controls `standard-financial/1`. `benchmark metrics` lists definitions, including disabled ones. The existing evaluation modules compute additional scores from saved records. `experiments.report` reuses task validation, raw digests, aggregation and export. The private join happens after runtime verification. Original answers, private references, review identities, credentials, raw evidence and free-text errors are excluded from the new exports. Store evaluation files separately and enforce access through filesystem permissions. Hashes detect drift against trusted inputs. They do not authenticate a rewritten local manifest.

| Metric family | Definition |
|---|---|
| Literal EM | Equality of the complete original Unicode strings |
| Normalized EM | Equality after `unicode-fa-en/1`. NFKC, case folding, Persian letter variants, Persian and Arabic digits, common diacritics, whitespace and half-space, grouping marks, decimal point, minus and percent signs. Articles and punctuation remain. |
| Token P/R/F1 | `financial-unicode/1` counts word runs, signed decimal tokens, currency symbols, percent and parentheses. With multiset overlap T and lengths P and G, use T/P, T/G and 2T/(P+G). No stopword removal or stemming. |
| ROUGE | `unicode-overlap/1` uses clipped unigram and bigram F1, longest common subsequence F1 and newline-segmented union-LCS F1. ROUGE-1 equals token F1 by design. Lsum requires a multiline long-form reference. No sentence model or implicit segmentation. |
| Semantic cosine | The existing sentence evaluator uses the dot product of L2-normalized embeddings in [−1, 1]. [Multilingual MiniLM](https://huggingface.co/sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2/tree/e8f8c211226b894fcb81acc59f3b34ba3efd5f42) supplies a common FA/EN encoder with a smaller offline footprint than pairwise contextual token alignment. The local-only interface verifies model identity and length. Empty, oversized or unavailable inputs have no score. The CLI and UI keep this metric disabled. Only test doubles were used. A real semantic study still needs an approved environment lock and weights. |
| Custom scalar equality | Compare one unambiguous decimal amount with explicit scale, sign and unit. Persian toman maps to 10 rial. Bare dollar and explicit USD stay separate. Percentages stay in percent units. No inferred currency, FX, rounding tolerance, table inheritance or arithmetic execution. A nonscalar reference is inapplicable. A nonmatching answer to a scalar target scores zero. |

Missing text references are unavailable. A generated empty answer against a nonempty target has zero lexical overlap. Empty overlap denominators use zero. An abstention remains identifiable. Retrieval-only trials do not receive answer scores. Failures, missing observations, unavailable resources or annotations and inapplicable conditions are reported separately from scored zeros.

### Verified retrieval

Only a complete verified relevance set for the selected level may be scored. The retrieval input is the saved initial ranking, before any EGAR follow-up search. Document identities include versions. Passages are distinct CDM source blocks within a versioned document. Both use first occurrence in rank order. For evidence, rank distinct chunk coordinate sets. Credit only fully covered source intervals with the same document, version, block and table/row/cell coordinates. A partial overlap earns no credit. A chunk can recover several targets but earns at most one new binary gain. This custom span convention can penalize a single chunk that covers multiple targets in nDCG.

For K in 1, 5 and 10, recall counts distinct verified targets recovered divided by all verified targets. Precision is the sum of binary gains divided by K, even for short lists. Hit rate is the indicator of at least one gain. MRR averages the reciprocal first positive rank over the available ranking, with zero on a valid miss. DCG sums gain at rank i divided by log2(i+1). The ideal places one gain at each rank up to min(K, number of targets). nDCG divides DCG by this ideal. Missing rankings or empty relevance annotations are unavailable.

`report.json` records scoring and generation fingerprints, protocol and input hashes, statuses and reasons. `results.csv` is UTF-8 with BOM, one row per trial and metric. Counts and coverage use all planned questions per method and repetition, including interrupted tasks. A missing task remains in the plan. A corrupt recorded artifact fails verification. Only defined values enter means. Overall results average repetitions within question before averaging questions. Report both the observed denominator and planned count to expose selection bias.

## Official sources and adaptations

### FinanceBench

The [paper, section 4.1](https://arxiv.org/abs/2311.11944) describes human assessment. The [pinned notebook](https://github.com/patronus-ai/financebench/blob/cc39aeb4afdf33909ee1412188bf89035950c2eb/evaluation_playground.ipynb) collects responses across different information conditions. It does not provide an automatic equivalent of that human decision. `fb.correct`, `fb.incorrect` and `fb.failure_to_answer` are label shares among separately reviewed predictions. An operational failure cannot supply a refusal label. Document, span, lexical and scalar scores are independent research diagnostics.

Both shared inventories retain all 150 question IDs. The audited [Phase 02B mapping](external-quality.md) covers 66/189 references and 51/150 questions completely. Nine more questions have partial coverage and 90 have none. The private audit checks the crosswalk digest, source identity, original zero-based page, quotation hash and every reference ordinal. It does not grant scientific approval. Incomplete span coverage affects eligibility for evidence measures only. Neither a shared pool nor a mapped reference authorizes restricted or oracle conditions.

### FinLFQA

The [paper, section 4](https://aclanthology.org/2025.findings-emnlp.908/) and [official repository](https://github.com/yitaoLong/FinLFQA/tree/df46eff0d5cf4247acb9485fe9754bf2d288a168) define additional answer, numerical and attribution measures. The [driver](https://github.com/yitaoLong/FinLFQA/blob/df46eff0d5cf4247acb9485fe9754bf2d288a168/evaluate.py) filters numerical references in source order. The [helper](https://github.com/yitaoLong/FinLFQA/blob/df46eff0d5cf4247acb9485fe9754bf2d288a168/utils/evaluate_utils.py#L115-L143) indexes a positional context list by original ID. With sorted IDs 302–1007, ID 302 selects 604. There are 404 wrong lookups and 302 out-of-range lookups when examined independently. An uninterrupted upstream call would stop on the first invalid index. Shuffling can also misalign numerical references. Validation IDs 0–301 can mask the indexing bug.

`finlfqa-id-aligned/1` joins prediction, context, clauses, numerical fields and attributions by release, split and original integer ID. Subsets preserve their explicit order and missing slots. Duplicate, Boolean, unknown or cross-split IDs fail. Raw annotations remain unchanged. No upstream code was executed. This is an adapted implementation without an upstream parity claim.

- `fl.rougeL_stemmed` uses numbered reference clauses and the released lowercase ASCII token rules. Snowball Porter replaces NLTK Porter. The targeted checks found differences for `skies/sky` and `ties/tie`. Bilingual ROUGE-L uses the original answer independently.
- Numerical P/R/F1 accepts already extracted values. Match distinct numbers one-to-one using maximum bipartite matching. For predicted x, scale s and gold y, require |sx−y| ≤ max(0.00001, 0.01 × max(|sx|, |y|)). The published scale set is in YAML. This removes repeated credit in the upstream any-match counting. Scale tolerance can obscure unit errors.
- Evidence P/R/F1 uses the mean of per-company set scores, as in the repository. Preserve original paragraph positions. Reject null, blank, unknown and out-of-range references for the affected metric. Missing extracted fields are unavailable. A known empty predicted set earns zero against valid labels. Knowledge recall uses exact unique eligible strings longer than ten characters and requires resolved reference candidates. These are structured overlap checks only.
- Official English BERTScore, the judge dimensions, execution success and code-result recall remain unavailable. Missing judgments receive no default score. No code interpreter, judge or model extraction path is invoked.

### Eligibility and next gate

| Condition | Methods | Additional eligibility |
|---|---|---|
| CodalBench structured fixture | B1–B6, P1, P2, A1 and separate E0–E3 | Document, passage and span diagnostics. Native v4 snapshots require reviewed or frozen unambiguous evidence for retrieval. Existing alternative-set metrics are unchanged. |
| FinanceBench shared, either inventory | Same methods on structured synthetic inputs | Document and verified span metrics separately. Human labels require a bound review. |
| FinLFQA supplied | `supplied-context` only | Long-form and adapted FinLFQA measures. No retrieval or EGAR. |
| FinLFQA derived | B1, B2, B3, B5 | Custom passage relevance only when independently available. Never infer it from official local slot numbering. |
| Full filings, restricted, oracle and real benchmark runs | Disabled | No scores or fabricated method combinations |

The next gate requires explicit acceptance, reviewed metric eligibility and missing-data policies, and a separate plan for claim attribution, grounded numerical reasoning and evidence faithfulness. Real models, evaluator parity, filing identification and representation approval remain separate decisions.
