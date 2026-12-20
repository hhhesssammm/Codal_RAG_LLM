# External Financial Benchmark Research Program

This log is independent of the historical CodalBench phase log. See [acquisition, contracts and PowerShell commands](external-benchmarks.md).

## Phase 0 • accepted

The repository and official specification audit was accepted on 20 December 2026. Its report and evidence JSON establish the baseline, dataset pins and previous findings. The thesis baseline is [08db5dd0cdbb8eda9db1810c9ff213c5f0679571](https://github.com/hhhesssammm/Codal_RAG_LLM/commit/08db5dd0cdbb8eda9db1810c9ff213c5f0679571). The external program had no implementation at that revision.

## Phase 1 • submitted for acceptance on 20 December 2026

Branch `feat/external-financial-benchmarks` starts at the accepted commit. Implementation and data verification are complete. **User acceptance is pending.** No permission to start Phase 2, execute real-model trials, score benchmarks, run a final evaluation or merge has been given.

### Commit history

| Revision | Scope |
|---|---|
| [d507389](https://github.com/hhhesssammm/Codal_RAG_LLM/commit/d50738940d1830221ee8dc5afdf1f600b637acbb) | CLI, typed releases, pinned acquisition, document metadata, private adapters, public projections, overlap analysis, alignment, snapshot provenance and packaging |
| [63c3f5c](https://github.com/hhhesssammm/Codal_RAG_LLM/commit/63c3f5c3eefe9e557c11c247a16d28bd21202481) | Offline adapter and end-to-end import contract tests with synthetic inputs |
| [b263b40](https://github.com/hhhesssammm/Codal_RAG_LLM/commit/b263b4030b4a49544fbea43809301c3c14339886) | Load pandas only when rendering the evaluation chart |
| This documentation revision | README, reproduction guide and this acceptance record. Use `git log -1 --format=%H -- docs/external-phase-log.md` to identify the log revision in a checkout. |

### Integrity and availability

The three imports used the same pinned source bytes with `notebook84`, `metadata360` and `none`. Counts below use the verified 360-document selection and its 84 referenced filings. The 84-document selection gave identical question coverage. The metadata-only selection correctly reports zero available PDFs.

| Observation | FinanceBench public | FinLFQA validation | FinLFQA test |
|---|---:|---:|---:|
| Imported / distinct original IDs | 150 / 150 | 302 / 302 | 706 / 706 |
| Structurally valid under v1 checks | 150 | 300 | 689 |
| Questions with verified original documents | 150 | 0 | 0 |
| Questions with supplied two-company context | — | 302 | 706 |
| Page-only mapping | 150 | — | — |
| Complete supplied-paragraph mapping | — | 300 | 690 |
| Partial supplied-paragraph mapping | — | 2 | 12 |
| No resolving paragraph reference | — | 0 | 4 |
| Resolving reference occurrences | 189 | 816 | 2,131 |
| Blank paragraph slots preserved | — | 38 | 112 |
| Reference clauses preserved | — | 999 | 2,446 |
| Rows with at least one metric input available | 150 | 302 | 706 |
| Fully evaluable under this release | 0 | 0 | 0 |

**FinanceBench.** All source records matched the merged mirror on the original release order and metadata join. Each of three upstream categories contains 50 questions. The 189 page references include six with index zero. Their original coordinates remain zero-based. No span, table or conversion-quality claim is made.

All 361 metadata rows were preserved. The paper describes 360 documents. The matching inventory consists of 360 unique names and 360 distinct SHA-256 digests. The public notebook selects 84 of these names. The pinned upstream tree contains eight additional PDF paths that are excluded. Both 2022 and 2023 remain attached to `FOOTLOCKER_2023_annualreport`, an unreferenced conflicting record. No period was selected as authoritative. Matching the paper's corpus size does not prove equivalence to the original experiment.

The 84 prior PDFs were checked against Phase 0 SHA-256 values. A further 276 files were retrieved from the same Git revision. All 360 passed Git blob and length checks, opened as PDFs and received SHA-256 pins, with 53,399 pages in total. The acquisition command verified this populated cache. Fresh transfer tests also retrieved all five data files and one pinned PDF through the adapter. No PDF text conversion was performed in Phase 1.

**FinLFQA.** No accession-level mapping to full original filings was verified. All paragraph positions and code strings remain intact. Evidence checks found two out-of-range validation rows. Test has five rows with an out-of-range index, seven with null attribution data and four further rows lacking any resolving reference. Three test rows also have inference links to absent clause IDs. Two overlap existing evidence issues. This accounts for 689 structurally valid rows versus 690 with complete paragraph mapping. No upstream defect was corrected silently.

### Metric inputs and leakage audit

- FinanceBench has 150 reference texts, 150 human-label input sets and 150 page-reference input sets when referenced PDFs are available. Page recall would be a separate diagnostic. Missing documents remove the page-based inputs. Official document-restricted conditions additionally require independent authorization.
- FinLFQA has 302 / 706 text reference inputs for ROUGE-L and BERTScore, 298 / 688 nonempty numerical lists, 300 / 690 fully addressable paragraph attribution sets and 25 / 147 conservative exact knowledge matches. The latter requires all qualifying reference strings longer than ten characters to occur in the candidate list. Another 170 / 383 rows show partial or absent literal overlap. No semantic mismatch is inferred. ROUGE-1, ROUGE-2 and ROUGE-Lsum remain additional planned measures.
- Derived retrieval has its own text and numerical input inventory. It generated 2,564 / 4,421 distinct nonblank ticker and passage pairs in separate pools. Full-document FinLFQA, privileged oracle export, generated-code execution and scoring are disabled.
- Every raw record in each snapshot was compared to its source object. Raw cache bytes were checked against the pinned hashes. All 361 metadata rows, context order and blank slots were checked. The public question key sets and independent document and passage inventories were checked across all three selections. No gold fields or overlap labels were exported. Synthetic mutations of private fields left the public projections unchanged. This establishes the data boundary only. No answering pipeline was run.
- In the private join, reverse-order placeholder predictions aligned on all 1,008 original IDs. Unit tests cover reordered answers, subsets, missing predictions, duplicates, unknown and cross-split IDs. The upstream evaluator was neither imported nor executed. The proposed Phase 4 evaluator version is `finlfqa-id-aligned/1`.

### Development and test overlap

| Level | Distinct shared values | Test rows affected |
|---|---:|---:|
| Original question ID | 0 | 0 |
| Normalized question | 0 | 0 |
| Ticker | 10 | 397 |
| Unordered pair | 3 | 23 |
| Complete supplied context | 2 | 10 |
| Normalized nonblank paragraph | 545 | 691 |
| Same ticker and normalized paragraph | 440 | 290 |

Normalization applies Unicode NFKC, case folding and whitespace collapse. Complete contexts retain original paragraph strings and order within ticker. All comparable Phase 0 counts were reproduced. Shared reporting language can cause overlap. No contamination is inferred from these counts. Sensitivity labels stay private and neither split was filtered.

### Reproduction evidence

These deterministic manifest digests include release metadata, the Python package fingerprint, output hashes and the selected PDF inventory. Changes to package source or directory contents may require a new version and comparison.

| Corpus | Manifest digest |
|---|---|
| notebook84 | `73c886b9da0bf9de403377a81724789741ceb29bc577f860347674d536aa693c` |
| metadata360 | `1cfd18928a368cc31cf5fda0024e82c9c3e19a167723c13cdbb54c0e42f11c30` |
| none | `f2a15f56361a7c637701ffd3db28d649d166ebcbf4ed0bd20459322d5cd9200d` |

### Offline regression results

Linux CPython 3.12.16 with the isolated Phase 0 research environment. The feature package was reinstalled editable before the final suite.

| Check | Observed outcome |
|---|---|
| Fresh baseline | 262 passed, 3 opt-in deselections, 12.53 seconds |
| New tests during development | First 28 unit tests passed. Three integration tests failed because their synthetic JSONL fixture emitted literal backslash-n separators. The fixture was corrected. All 31 passed, followed by 33 passes after adding two safeguards. |
| Final focused run | 33 passed, 2.11 seconds |
| Checkpoint and recovery | Existing focused test passed, 18 synthetic checkpoints. Also included in full runs. |
| Full suite with JUnit | 295 passed twice, 3 deselected each, 15.34 and 15.30 seconds. Each had 230 unit and 65 integration tests. |
| Strict CI pytest command | 295 passed, 3 deselected, 15.27 seconds. Encoding and unraisable warnings treated as errors. |
| Dependency and static checks | pip check and configured Ruff checks passed |
| Packaging | Both isolated and nonisolated sdist and wheel builds passed. Inventory included, no PDFs or raw JSONL in packages. A wheel installed outside the checkout reproduced the notebook84 integrity report. |

The three exclusions are the existing opt-in cached encoder, provider and converter tests. All timeouts and baseline tests are unchanged. During the startup investigation, the evaluation page imported pandas even when opening the assistant. The traced evaluation module import was about 589 ms including pandas and about 8 ms after deferral. Five fresh-process EGAR runs passed before and five after, with two additional successful import traces. The old three-second timeout did not recur here. Its original root cause remains unconfirmed. Windows results should be taken from CI for the delivered commit.

### Remaining prerequisites

Obtain explicit Phase 1 acceptance and Phase 2 authorization. Preserve both corpus namespaces, review the conflicting filing periods, define the audited conversion sample, retain original page zero alongside future canonical page one, and review text, table and unit alignment. Establish independent FinLFQA filing identifiers and rights before any full-filing claim. Keep the evaluator correction, code isolation review and model authorization outside this phase.
