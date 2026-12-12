# CodalBench v4 contract

`benchmark.schema.template()` is the empty question contract. `snapshot(documents, questions, version, corpus_version, mode)` builds a validated, self-contained JSON snapshot. Official and custom snapshots use the same schema. The generated v2 planning file from `codalbench-template` remains a legacy inventory.

|Object|Required semantics|
|---|---|
|Snapshot|schema_version 4, dataset_version, corpus_version, mode, synthetic, documents, questions, taxonomy_version, taxonomy_hash, corpus_hash and dataset_hash|
|Document|metadata, Markdown, page_numbers, ordered blocks. Metadata carries document_id, document_version, company_id, company, symbol, aliases, industry, financial_year, financial_period, publication_date, notice_id, split, source_url, source_hash, converter and converter_version|
|Block|block_id, kind, text, page_number when known, page-local Markdown line range, section_id, parent_section_id, heading_path. Tables add table_id, rows and column cells with half-open offsets|
|Question|question_id, question_text, question_origin, question_type, task_type, company_id, industry, split, boolean answerability, reference_answer, acceptable_answer_variants, gold_claims, gold_evidence_sets, alternative_evidence_sets, expected_conceptual_labels|
|Numeric gold claim|numeric, numerical_ground_truth, expected_calculation (operation name), expected_units, expected_financial_period, operands, financial_policy. See [financial validation](financial-validation.md)|
|Review|annotation_status, annotation_version, annotator_id, reviewer_id, review_notes, disagreements, automatic_review, synthetic, human_review when validated|
|Gold claim|claim_id, claim_text, inference_level, conceptual_labels, evidence_sets and optional acceptable_answer_variants. A latent claim also requires complementarity|
|Evidence|document_id, document_version, block_id, table_id, row_id, column_id, start, end, page_number, text, evidence_id. Nullable coordinates denote inapplicable or unknown fields|

`span(doc, block, start, end)` uses Unicode character indices into the unchanged block. Start is inclusive and end exclusive. `span(doc, table, row_id=..., column_id=...)` derives a cell, omitting the column selects a row. Row 0 holds headers, row 1 is the Markdown divider and the first body row is row 2. A cell cannot borrow another row's identical value. Evidence IDs derive from versioned coordinates and block identity. Document blocks are stable within an immutable conversion. Do not retain annotations across a changed source without re-resolution. PDF pixels and glyph bounds are outside this coordinate system.

Within a claim, all spans in one list are necessary together. The outer list means alternatives. At question level, supply complete sufficient paths covering every claim or let the evaluator deduplicate the Cartesian product. Above 10,000 products explicit question paths are required. No gold chunk IDs are stored. Generated references use local chunk citations linked to source_evidence_ids and source_locations. Those locations are candidate support and require actual verification.

`proposal` validates 20 companies in five industries, four companies per industry, one development company per industry, three annual reports per company for 1401–1403, 60 development answerables, 180 test answerables, 20 test controls and 260 reviewed frozen questions. `custom` keeps company isolation, source validity and provenance, and supports other counts and provisional drafts. A custom snapshot hash locks that revision even while its SQLite draft evolves. SQL revision history remains local. Keep a backup of the database, originals and snapshots.

The public projection contains only question_id and question_text. The generator receives the text and packed context. There is no gold company filter. The independent evaluation step checks snapshot and artifact hashes before reading private answers. Hashes detect accidental divergence, not malicious re-signing. Keep test access and reviewer identities under institutional controls.

## Upgrade and review

Read frozen v3 snapshots with their original hashes. Create a fresh v4 draft and version for new official work. Resolve the sources again and assign each result to its own claim. Never copy a scalar question result across several claims. In v4 leave question-level numerical fields null. Mark a date-only claim with `numeric=false` and `non_numeric_reason` if it contains digits. Explicit financial quantities require a numerical reference. A numerical reasoning task requires at least one numeric claim and classification of its other claims.

Record origin and annotation history. Proposal items need a positive annotation revision, frozen status, an independent reviewer and an affirmative human review. Keep machine suggestions as drafts and automatic judgments in their own field. Shared double coding is optional and applies only to the preselected sample.

### Independent annotation panel

1. The trusted operator opens `Panel(Studio(database_path))` from `benchmark.reliability` and `benchmark.store`. Before collecting responses call `plan(name, [(question, claim_id), ...], rater_ids)` with distinct reviewers. The plan binds each unit to a question revision and claim.
2. Send each reviewer only `assignment(name, rater_id)`. The payload omits draft classifications and peers’ votes. Keep SQLite private. Collect `vote(name, unit, rater_id, level=level, labels=labels, human=True)` once per reviewer and unit. Null means missing and an empty label list means all labels were judged absent.
3. Inspect `agreement(name)` for nominal inference level and one binary variable per label. Use `adjudicate(name, actor, final, reason)` with a complete map from unit to `{level, labels}`. This stores pre-resolution agreement and a separate decision and closes voting atomically. Keep `archive(name)` with raw ratings, hashes and resolution. Transfer the reviewed decision into the annotation workflow with its rationale. Panel closure alone never freezes the dataset.

### Output review

The separate `review-packet` v2 export is shuffled. It includes claim and level, reference evidence and original source locations with document identity, company, period, page, heading path, block, table, row, column and offsets when available. Resolve even A1 against canonical blocks only during scoring. Unknown locations stay unknown. Supply the original by ID under controlled access. Store the key privately. Altered inputs and obsolete v1 packets are rejected. Regenerate a packet for an older run and retain its original judgments separately.
