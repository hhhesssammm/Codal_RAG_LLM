# Study release gates

|Order|Owner and decision|Evidence needed to proceed|
|---|---|---|
|1|Corpus steward selects valid annual reports and amendments|Originals, hashes, split roster and exclusion ledger|
|2|Document reviewers choose conversion workflow|Same stratified target of 60 pages, annotated alignment, financial and RTL error log for both converters|
|3|Financial experts calibrate taxonomy and annotation protocol|Development pilot, sufficiency rationales, calculation roles, label definitions, discrepancy log and sample size assessment|
|4|Research engineer selects fixed settings|Development encoder comparison, reranker viability, metadata validity, routing failures, pinned tokenizer and measured budget/cost|
|5|Investigators lock the study|Frozen snapshots, test access controls, predeclared contrasts, judge model and process, policy for missing cases and rater participation|
|6|Operator runs and audits|Nine arms, separately registered EGAR and diagnostic runs. Reconcile all failures and verify complete coverage before reporting|
|7|Independent reviewers and statistician report|Blind claim decisions, agreement where available, company effects and intervals, error taxonomy and limitations|

Engineering follow-ups depend on measured problems. Priorities are stronger PDF coordinate and cross-page alignment, reproducible model deployment checks, externally authenticated review, job locking and remote cancellation. Explore parent-child or neighboring retrieval only as explicit additional registry entries. The primary P2 specification excludes those interventions.

## Paired conversion evidence for gate 2

Use [conversion/2](../src/codal_rag/documents/audit.py) with the same 60 distinct source hash and page-number pairs for Docling and PyMuPDF4LLM. The original, controlled Markdown, blocks, page mappings and correction history belong to a single inventory. The steward first prepares a candidate conversion, then repeats the audit against the final controlled snapshot.

- Reference JSON requires `pages`, `synthetic`, `annotator`, `annotation_version`, `human_reviewed` and `absent_strata`. Map every absent stratum to an explanation. The allowed strata are `text`, `table` and `scanned`. Do not invent a quota or a source location.
- A reference page requires `source_hash`, a positive `page_number`, `stratum`, `source_location`, selected `text`, `headings` keyed by text and occurrence with positive integer levels, and `cells` keyed by stable alignment IDs. Each cell has `value`, `row`, `column`, `source_location`, `period`, `unit` and `negative`. Use null for unknown optional attributes. Tables need reference cells.
- Prediction JSON has keys `docling` and `pymupdf4llm`. Each holds `version` and aligned `pages` with the same page identifiers, texts, headings, cell keys and an array `errors`. Reviewers record applicable error codes per page from `rtl`, `zwnj`, `digits`, `negative_sign`, `merged_cells`, `header_repetition`, `unit_inheritance`, `period_alignment` and `page_provenance`.
- Inspect counts, heading F1 and level accuracy, character error rate, exact cell values, joint row/column alignment and preservation of known financial attributes and location. The decision JSON contains `status` (pending, approved or rejected), `reviewer`, `reason`, `selected` and `exceptions` keyed by original hash. Each exception requires `reason` and `approved_by`. Missing pages remain visible and block approval. The approved converter and versions must match all documents except declared deviations. No numerical pass threshold is built in.
- For manual corrections call `Archive.correct(document_id, pages, reviewer=reviewer, reason=reason, prior_hash=digest(previous_document))`. Keep the same page mapping. Retain the former canonical artifact and original. Re-resolve affected spans, version the dataset and regenerate the audit before freeze. A newly issued report amendment instead uses the explicit supersession workflow.
