# External Financial Benchmark Research Program

This log is independent of the historical CodalBench phase log. See [acquisition, contracts and PowerShell commands](external-benchmarks.md).

## Phase 0 • accepted

The repository and official specification audit was accepted on 20 December 2026. Its report and evidence JSON establish the baseline, dataset pins and previous findings. The thesis baseline is [08db5dd0cdbb8eda9db1810c9ff213c5f0679571](https://github.com/hhhesssammm/Codal_RAG_LLM/commit/08db5dd0cdbb8eda9db1810c9ff213c5f0679571). The external program had no implementation at that revision.

## Phase 1 • accepted on 21 December 2026

Branch `feat/external-financial-benchmarks` starts at the accepted commit. The user accepted [8b9eca5777e3129d89db9c5a7142d03ebddcceee](https://github.com/hhhesssammm/Codal_RAG_LLM/commit/8b9eca5777e3129d89db9c5a7142d03ebddcceee) and authorized Phase 2 engineering. [All three Phase 1 CI jobs](https://github.com/hhhesssammm/Codal_RAG_LLM/actions/runs/50655775781) passed 295 tests with three existing exclusions each.

### Commit history

| Revision | Scope |
|---|---|
| [d507389](https://github.com/hhhesssammm/Codal_RAG_LLM/commit/d50738940d1830221ee8dc5afdf1f600b637acbb) | CLI, typed releases, pinned acquisition, document metadata, private adapters, public projections, overlap analysis, alignment, snapshot provenance and packaging |
| [63c3f5c](https://github.com/hhhesssammm/Codal_RAG_LLM/commit/63c3f5c3eefe9e557c11c247a16d28bd21202481) | Offline adapter and end-to-end import contract tests with synthetic inputs |
| [b263b40](https://github.com/hhhesssammm/Codal_RAG_LLM/commit/b263b4030b4a49544fbea43809301c3c14339886) | Load pandas only when rendering the evaluation chart |
| `8b9eca5` | README, reproduction guide and original submission record |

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

### Prerequisites recorded at Phase 1 submission

User acceptance and authorization were subsequently received. Preserve both corpus namespaces, review the conflicting filing periods, define the audited conversion sample, retain original page zero alongside future canonical page one, and review text, table and unit alignment. Establish independent FinLFQA filing identifiers and rights before any full-filing claim. Keep the evaluator correction, code isolation review and model authorization outside this phase.

## Phase 2 • engineering accepted

The user accepted the engineering baseline on master at [05a9715](https://github.com/hhhesssammm/Codal_RAG_LLM/commit/05a9715bde2ae8897b385e543adc8592c376d279). User-reported Windows regression passed 307 tests with three existing deselections. Ruff, builds and the Streamlit review passed. Scientific converter approval remains pending. See the [architecture, PowerShell and review instructions](external-documents.md). Commits on `feat/external-financial-benchmarks` follow the accepted Phase 1 revision.

| Revision | Scope |
|---|---|
| [2ab86d4](https://github.com/hhhesssammm/Codal_RAG_LLM/commit/2ab86d4329164a7106b41337848363cb2d352094) | Extend archive adapters and CDM, verify snapshots, preserve passage coordinates, run paired conversions and private evidence joins |
| [7440a23](https://github.com/hhhesssammm/Codal_RAG_LLM/commit/7440a238ab21a8b75e0e38a1398ce743f8c3ac70) | Synthetic integrity, recovery, provenance, isolation, mapping and human review controls |
| Documentation commit | README, this log and the Phase 2 guide. Resolve with `git log -1 --format=%H -- docs/external-documents.md`. |

### Source accounting

- The two accepted Phase 1 snapshots passed manifest, regenerated artifact, registry, cache and SHA-256 checks. The independent namespace inventories retain 84 documents and 12,013 pages for notebook84, and 360 documents and 53,399 pages for metadata360. The 84 are a subset. Metadata360 retains all 361 metadata rows and five report types. FOOTLOCKER retains both 2022 and 2023 with no single report year. No extra upstream PDF was ingested.
- The sample used only independently available PDF properties. Both converters operated on one page per selected document. None of the 360 documents has a scientifically approved complete conversion. No full-corpus run occurred.
- FinLFQA retained 302 validation and 706 test records. Ordered paragraph slots total 12,640 and 28,155, respectively, including 38 and 112 blank positions. Derived pools have 2,564 and 4,421 distinct ticker/text pairs. The private join preserved clause evidence values exactly. It found 816 and 2,131 addressable links plus 2 and 21 invalid or null link entries. Empty lists are retained separately in the original coordinates.
- [Long et al., section 3.2](https://aclanthology.org/2025.findings-emnlp.908.pdf) describes same-quarter Form 10-Q reports. The released record fields contain no filing identifier. No context slot contained a standard dashed accession or SEC archive URL. Dates, quarter mentions and tickers cannot establish an accession or the authoritative document revision. No original FinLFQA filing association was verified. Obtain an author crosswalk or independently verify issuer, accession, quarter, amendments and source correspondence before enabling full-document retrieval.
- Independent checks compared every supplied paragraph, index, company order, blank and clause coordinate to the pinned release. Derived outputs have no original task keys or clause data. The mapping and audit jobs created no runtime directory. The private manifest, page images, evidence and answer files remain outside Git. This checks serialization and access contracts. No answering system was executed.

### Paired diagnostics v1

The predefined rule `fb-layout/1` ranks two page numbers per source by a digest of design, source hash and page. Inspecting all 720 probes produced 312 table proxies, 298 dense text proxies, 51 complex proxies and no page meeting the image-dominant scan rule. The remaining probes were unclassified. There were no probe errors. Select distinct sources in fixed order with quotas of 6 scanned, 14 complex, 20 table and 20 text, then fill missing slots deterministically from the remaining candidates. The final set had 24 text, 22 table and 14 complex pages. These are heuristic strata, not human labels. The bounded probe cannot establish absence of scans in the rest of the corpus.

- Sample digest `75b28d244e460643fb1cd544e4e37d87b238d48acece4532c1cfadc29ec5e986`
- Paired output digest `faa13bc1b0c10619a9128b6d2dc477b5139415c06e6556c5ab18f6cc9fd4e8ec`
- Docling Slim 2.158.0, Core 2.110.0 and Parse 7.29.1 used NativePdfPipeline, one parser thread, no model weights, page images or picture images.
- PyMuPDF4LLM 2.2 and PyMuPDF 2.2 used page-local header detection, strict line tables, Markdown and force_text. Layout inference and OCR were disabled. An initial layout-enabled attempt was halted by automatic approval review after four outputs because of an attempted Microsoft telemetry connection with an unverified payload. All four outputs were excluded. The replacement profile used a different cache key and no ONNX model. Network sockets and ONNX Runtime imports were blocked during the measured offline runs. No QA model, inference provider or generated code was used.

| Automated observation | Docling native | PyMuPDF4LLM rules |
|---|---:|---:|
| Attempted | 60 | 60 |
| Nonempty conversions accepted by the parser | 60 | 59 |
| Page failures | 0/60 | 1/60 |
| Pages with explicit CDM headings | 0 | 1 |
| Pages with explicit CDM tables | 0 | 4 |
| Matched numeric string occurrences versus native text | 2,166 / 2,168 | 2,150 / 2,168 |

These counts describe outputs, not accuracy. The native PDF text comparator shares a dependency with PyMuPDF4LLM and contains no reviewed reading order, sign, scale or cell labels. Human annotation coverage is **0/60**. Heading F1, level accuracy, CER, cell and row/column alignment, units, negative values, periods and cell locations remain unmeasured on real pages. The accompanying private packet contains the images, both output records for each page, blank reference fields and hashes. The audit requires human alignment and review.

Visual spot checks by the assistant, separate from human measurement, found the following.

- AES 2015 10-K, PDF page 263, has a populated two-column subsidiary listing. The rules converter returned no text and the failure persisted on retry. Native extraction flattened the rows.
- Boeing 2021 10-K, PDF page 99, has separate severance rows and period columns. The rules output folded several rows into a multiline cell, exposing a structural error despite its nonempty status.
- AMD 2017 10-K, PDF page 228, has a certification title. Bold or plain text can survive while the hierarchy is lost. Heading and repeated-header handling require review.

### Private evidence diagnostics

The 150 questions have 189 evidence occurrences on 168 distinct pages of 84 PDFs. Six reference index zero. Every original index was mapped to its one-based PDF page. Diagnostic source extraction read those pages privately. This is separate from the 60-page sample and cannot affect runtime conversion.

| Status | Occurrences |
|---|---:|
| Unique literal span | 3 |
| Verified structural text join | 63 |
| Unique partial fragment, review required | 116 |
| Ambiguous complete positions | 0 |
| Page only | 7 |
| Unresolved page or quotation | 0 |

All references had full positional matches for 51 questions. The remaining 99 lack at least one complete match. A separate check resolved the stored complete and candidate offsets against their page digests, raw blocks and source revisions. Complete spans reproduced the entire whitespace-normalized quotation. Report digest `b76c5d9c36c5dce38d38d162d32478281cc02817652a1148001fb258a17d7183`. No fuzzy, partial or page-only result was promoted to gold. Retrieval recall, evidence coverage, citation support and cell-level numerical grounding cannot be certified against an unapproved conversion. Do not silently score only the 51.

### Resources, recovery and regression

- Cold paired CLI run, Linux CPU, Python 3.12.16. Converter calls took 15.94 and 29.07 seconds in total, respectively. The full audit job took approximately 81 seconds including snapshot checks, preflight, image rendering and export. Single-process spot observations were about 317 MiB peak for the native loop and 295 MiB for the rules loop. Reserve at least 2 GiB per worker for planning. No GPU was needed.
- Linear extrapolation to 53,399 pages yields about 3.9 and 7.2 CPU-worker hours of converter calls, respectively, or roughly 11.1 hours for both in sequence. Plan 1–2 days with validation, retries and slow pages. Estimated page record sizes are 2.24 and 1.44 GB, plus about 0.50 GB of receipts and conversion objects and 0.72 GB of source cache. Reserve 10–15 GB free for both profiles and staging, excluding environments, OCR, full-page image collections and indexes. This extrapolation uses bounded one-page jobs and is not a throughput guarantee.
- Two replays each reused 119 successful receipts and retried the single failed conversion. The same paired digest recurred. Separate tests exercised interruption, corruption, stale correction rejection, revision and configuration changes and cross-corpus reuse. Both snapshot manifests and all 368 output file hashes were independently checked.
- The unchanged baseline passed 295 tests with 3 opt-in deselections. The first combined development run had 11 passes and one incorrect synthetic assertion about the heading F1 denominator. Its expected count was corrected to include reference and predicted headings. An intermediate full suite passed 306 tests. The final focused file set passed 15 tests, including 12 added tests.
- A concurrent full run had 305 passes, two failures and three deselections. The evaluation UI hit the unchanged three-second Streamlit timeout. Git HEAD moved between freeze and verification during commit recording, and the study gate flagged a protocol change. The gate includes Git provenance. With a fixed revision and no conversion job, both tests and the EGAR UI test passed together. Two subsequent strict full runs each passed 307 tests with three existing exclusions, in 29.55 and 32.88 seconds. Intermittent UI timing remains an open risk. No timeout or baseline assertion changed.
- pip check, conversion environment checks, Ruff, source and wheel builds passed. Check GitHub Actions for the Windows and Linux runs on the submitted revision.

### Before Phase 3

Obtain explicit acceptance and separate authorization. Resolve conversion quality through independent annotation and review, including layout, scanned coverage, tables, signs and period columns. Approve an implementation profile and bounded resource plan before expanding conversion. Validate crosswalks to approved CDM spans. Keep unsupported filings and partial mappings explicitly ineligible for affected metrics. Continue to separate official supplied context from any derived retrieval experiment.

## Phase 02B • engineering accepted on 22 December 2026

The feature branch `feat/external-phase-02b-document-quality` starts at the verified master `05a9715bde2ae8897b385e543adc8592c376d279`. The [technical report and Windows instructions](external-quality.md) cover the paired comparison, private Streamlit review, evidence audit, limitations and proposed acceptance criteria.

| Revision | Scope |
|---|---|
| [d67ad0a82c4f69517af44a50908b913f5ad6532b](https://github.com/hhhesssammm/Codal_RAG_LLM/commit/d67ad0a82c4f69517af44a50908b913f5ad6532b) | Geometry adapter, logical line binding, private packet, CDM crosswalk, UI and measurement contract |
| [006ff0ef8c1c8c4901484c28700f499656701e42](https://github.com/hhhesssammm/Codal_RAG_LLM/commit/006ff0ef8c1c8c4901484c28700f499656701e42) | 19 synthetic unit and integration cases |
| Submission | Resolve the report revision with `git log -1 --format=%H -- docs/external-quality.md`. [Branch CI runs](https://github.com/hhhesssammm/Codal_RAG_LLM/actions/workflows/research.yml?query=branch%3Afeat%2Fexternal-phase-02b-document-quality) record the Linux and Windows jobs. |

### Results and gates

- Linux Python 3.12.16. Strict baseline 307 passed, three existing opt-in deselections in 15.86 s. Focused additions 19 passed in 2.11 s. Strict full suite at the test revision 326 passed, zero failed, three existing opt-in deselections in 17.85 s. No baseline test or timeout changed. The historical Streamlit timing failure did not recur locally. No claim of permanent resolution.
- Ruff and pip check passed. The source archive and wheel built using the existing environment. Both were inspected for the new modules and excluded private artifacts. Local Chromium smoke tests showed the same Streamlit entry point rendering the comparison, cell coordinates and review controls. Synthetic tests exercised draft, import, export, disagreement, provenance, isolation, recovery and invalid-input handling.
- The frozen 60 pages produced 179 successful conversions over three profiles, with one rules failure retained. A fresh build reproduced the replay packet. All 120 original observations were preserved. All 168 private evidence pages passed the final coordinate audit. Verified coverage stayed at 66 of 189 references and 51 of 150 questions with full coverage. The 123 incomplete references remain incomplete.
- FinLFQA retained 302 validation and 706 test records, 150 blank slots and 23 invalid links. All five regenerated runtime files matched Phase 2. Complete filings remain unverified. No generated code was executed.
- At submission, **engineering** awaited user acceptance. **Human annotations** are 0 of 60 independently reviewed. **Scientific approval** remains pending. **Evidence mapping** is traceable for complete spans and insufficient for general scoring. **Full-corpus conversion** and **Phase 3** were then unauthorized. No QA, benchmark-wide retrieval, scoring, model run or master merge took place during that implementation.

The user subsequently reported 326 passes, zero failures and three existing opt-in deselections on Windows, accepted the engineering work and approved the merge. GitHub master was verified at [655d112ea0c6b8e77bc6a63e733aed15459c90af](https://github.com/hhhesssammm/Codal_RAG_LLM/commit/655d112ea0c6b8e77bc6a63e733aed15459c90af). Phase 03 was authorized independently of converter approval.

## Phase 03 • engineering accepted

Branch `feat/external-phase-03-benchmark-integration` starts at the accepted master above. [Implementation and 27 new tests](https://github.com/hhhesssammm/Codal_RAG_LLM/commit/66dac8554591c3f176ed49e5322b6324cc03753b) integrate public dataset projections with the existing laboratory, registry and trial manager. The [integration guide](external-integration.md) records method constraints, Windows verification and configuration. Use `git log -1 --format=%H -- docs/external-integration.md` for the submission documentation revision and [branch CI](https://github.com/hhhesssammm/Codal_RAG_LLM/actions/workflows/research.yml?query=branch%3Afeat%2Fexternal-phase-03-benchmark-integration) for independent Linux and Windows results.

- Public inventory checks matched pinned files for 150 FinanceBench IDs in each separate 84/360 inventory and 302/706 FinLFQA IDs on both supplied and derived tracks. All 150 blank slots remain. Derived pools contained 2,564/4,421 passages. Test data was limited to integrity and inventory checks.
- Synthetic tests exercised all 13 methods on structured English data, Persian compatibility, independent EGAR, shared P2/A1 boundaries, context-only generation, source and checkpoint isolation, secret redaction, and fail-closed method selection. The initial focused UI assertion assumed selection persisted across track changes. The test now explicitly selects B2 and P2. Final focused run with unrelated environment overrides injected passed all 27 tests in 2.85 s.
- Linux Python 3.12.16 at `66dac8554591c3f176ed49e5322b6324cc03753b`. One complete strict offline run passed 353 tests in 18.26 s with zero failures and three existing opt-in deselections. No timeout or exclusion changed. Ruff and pip check passed. The source archive and wheel built in the existing environment. Inspection confirmed packaged YAML and modules. The wheel returned the 55,640-slot plan and zero authorized trials.
- No real inference, benchmark retrieval, scientific scoring, new PDF converter, full-corpus conversion or master update. At submission, acceptance, Phase 4 and real execution required separate decisions. Unverified evidence and original filings limit their respective tracks. No method-performance claim follows from these checks.

The owner accepted Phase 03 engineering and merged it. The verified master and Phase 04 baseline were [17a3675c49ab69aa7ab1a192eaa0ee5719ead442](https://github.com/hhhesssammm/Codal_RAG_LLM/commit/17a3675c49ab69aa7ab1a192eaa0ee5719ead442).

## Phase 04 • submitted for engineering review

Branch `feat/external-phase-04-evaluation-metrics`. [Implementation and 34 regression cases](https://github.com/hhhesssammm/Codal_RAG_LLM/commit/a3a4dc40cb38c212c63ee634ec6469765440b311) extend the saved-run reports, evaluation modules and existing Streamlit evaluation page. The [metric contract](external-metrics.md) records formulas, official sources and differences, applicability, reproducible commands and restrictions. Resolve this documentation revision with `git log -1 --format=%H -- docs/external-metrics.md`. [GitHub Actions](https://github.com/hhhesssammm/Codal_RAG_LLM/actions/workflows/research.yml?query=branch%3Afeat%2Fexternal-phase-04-evaluation-metrics) records the independent matrix.

- Reproduced the released context lookup with synthetic identifiers. Among 706 test IDs, 404 lookups selected a different ID and 302 exceeded the list length. The new ID join also corrects the numerical ordering defect. Tests exercised synthetic records over both official ID ranges, shuffled and missing predictions, subsets and malformed links. No published evaluator code or generated calculation was run.
- Rechecked the accepted FinanceBench crosswalk without scoring. The pinned 189 references still span 150 questions. Complete coverage remains 66 references and 51 questions. The 99 incompletely covered questions remain in inventory.
- The initial unit run had 17 passes and 10 failures from third-party imports under strict encoding checks. NLTK and regex produced encoding warnings. Replaced those dependencies with local bilingual overlap measures and pinned Snowball Porter. Kept strict checks unchanged. Using a shared tokenizer, 250 seeded synthetic bilingual pairs matched all 1,000 ROUGE outputs from rouge-score 0.1.2 within 1e-10. Two of eight English word-pair probes differed between the Porter implementations. Keep the stemmed result explicitly adapted.
- Final targeted run passed 35 checks including the native checkpoint regression. The single complete Linux Python 3.12.16 regression at `a3a4dc40cb38c212c63ee634ec6469765440b311` passed 387 tests in 26.12 s, zero failed, three existing opt-in deselections. Ruff, pip check, source and wheel builds passed. Both distributions included the metric policy and modules. The wheel rescored a saved two-question synthetic run. No timeouts or exclusions changed.
- No real scoring or inference, new conversion, method performance claims, master update or Phase 05 execution. Engineering acceptance and Phase 05 authorization remain pending.
