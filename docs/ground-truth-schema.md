# CodalBench v3 contract

`benchmark.schema.template()` is the empty question contract. `snapshot(documents, questions, version, corpus_version, mode)` builds a validated, self-contained JSON snapshot. Official and custom snapshots use the same schema. The generated v2 planning file from `codalbench-template` remains a legacy inventory.

|Object|Required semantics|
|---|---|
|Snapshot|schema_version 3, dataset_version, corpus_version, mode, synthetic, documents, questions, taxonomy_version, taxonomy_hash, corpus_hash and dataset_hash|
|Document|metadata, Markdown, ordered blocks. Metadata carries document_id, document_version, company_id, company, symbol, aliases, industry, financial_year, financial_period, publication_date, notice_id, split, source_url, source_hash, converter and converter_version|
|Block|block_id, kind, text, page_number when known, page-local Markdown line range, section_id, parent_section_id, heading_path. Tables add table_id, rows and column cells with half-open offsets|
|Question|question_id, question_text, question_origin, question_type, task_type, company_id, industry, split, boolean answerability, reference_answer, acceptable_answer_variants, gold_claims, gold_evidence_sets, alternative_evidence_sets, expected_conceptual_labels|
|Numeric task|numerical_ground_truth, expected_calculation (operation name), expected_units, expected_financial_period. Repeat these per numerical claim in mixed answers|
|Review|annotation_status, annotation_version, annotator_id, reviewer_id, review_notes, disagreements, automatic_review, synthetic, human_review when validated|
|Gold claim|claim_id, claim_text, inference_level, conceptual_labels, evidence_sets and optional acceptable_answer_variants. A latent claim also requires complementarity|
|Evidence|document_id, document_version, block_id, table_id, row_id, column_id, start, end, page_number, text, evidence_id. Nullable coordinates denote inapplicable or unknown fields|

`span(doc, block, start, end)` uses Unicode character indices into the unchanged block. Start is inclusive and end exclusive. `span(doc, table, row_id=..., column_id=...)` derives a cell, omitting the column selects a row. Row 0 holds headers, row 1 is the Markdown divider and the first body row is row 2. A cell cannot borrow another row's identical value. Evidence IDs derive from versioned coordinates and block identity. Document blocks are stable within an immutable conversion. Do not retain annotations across a changed source without re-resolution. PDF pixels and glyph bounds are outside this coordinate system.

Within a claim, all spans in one list are necessary together. The outer list means alternatives. At question level, supply complete sufficient paths covering every claim or let the evaluator deduplicate the Cartesian product. Above 10,000 products explicit question paths are required. No gold chunk IDs are stored. Generated references use local chunk citations linked to source_evidence_ids and source_locations. Those locations are candidate support and require actual verification.

`proposal` validates 20 companies in five industries, four companies per industry, one development company per industry, three annual reports per company for 1401–1403, 60 development answerables, 180 test answerables, 20 test controls and 260 reviewed frozen questions. `custom` keeps company isolation, source validity and provenance, and supports other counts and provisional drafts. A custom snapshot hash locks that revision even while its SQLite draft evolves. SQL revision history remains local. Keep a backup of the database, originals and snapshots.

The public projection contains only question_id and question_text. The generator receives the text and packed context. There is no gold company filter. The independent evaluation step checks snapshot and artifact hashes before reading private answers. Hashes detect accidental divergence, not malicious re-signing. Keep test access and reviewer identities under institutional controls.
