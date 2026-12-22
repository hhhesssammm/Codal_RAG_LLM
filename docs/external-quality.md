# Phase 02B | Document quality and evidence alignment

22 December 2026 · Engineering submitted for review · **Scientific approval pending**

The new geometry profile emitted more candidate structure on the same pages. None of the three profiles has independent accuracy labels. Verified FinanceBench coverage remains **66 of 189 references** and **51 of 150 questions with all references located**. The new result is traceability from those native spans into a candidate CDM. No converter has been selected.

## Technical investigation

The original Codal Archive adapters already retain Markdown, conversion identity and source metadata. The CDM parser supplies heading paths, row and column IDs, offsets, financial cues and source resolution. Phase 2 already supplied immutable external snapshots, native line witnesses, table flags, the two PDF profiles, an atomic conversion store and a fixed paired sample. The external adapters keep question projection and evaluation joins separate. The existing document-management view, theme and Streamlit entry point now also support a local review session.

- `documents/geometry.py` reads physical lines and font information from the same PDF native extraction as `documents/locations.py`. It uses the character-weighted modal font size, size ratios and boldness for heading candidates. It clusters midpoints within 0.38 body em, separates wide horizontal gaps at 1.35 em and checks recurring columns. It accepts sparse rows only if positions remain monotonic. Long aligned prose on both sides of a persistent gutter takes column-major order. Ambiguous layouts remain text with warnings. Blank cells stay blank. A delimiter does not certify the first row as a financial header.
- `documents/ingestion.py` and `canonical.py` add optional logical lines for external input. The original Persian parser defaults are unchanged. The new path preserves literal signs, currency, precision and dates. It supplies **cues**, without assigning units or periods to values by inference. Headings are page-local. Possible notes, repeated headers and adjacent-page continuations require review. The continuation helper only compares adjacent pages of the same version and configuration. It never stitches tables. Real multipage accuracy is unmeasured because the frozen design selects one page per file.
- `benchmark/external/conversion.py` retains the original two identities. The geometry receipt binds the PDF SHA-256, page and full profile to an immutable Markdown plus layout object. A fresh CDM is built in the declared corpus namespace on reload. Failures are recorded and retried. Hash, provenance and position errors fail closed. Private purpose markers distinguish quality and evidence stores. Use fresh destinations for each publication. Interrupted jobs can reuse their own receipts.
- `quality.py` and `review.py` process the pinned inventory and blinded design. Worker inputs consist of the selected PDF jobs and file metadata. `crosswalk.py` alone performs the new reference join in an evaluation-only output. Evidence-page selection, diagnostics, annotation labels and evaluator state do not enter model, indexing, routing or EGAR inputs. The five Phase 2 runtime files regenerated identically, byte for byte. The two jobs have no runtime export.
- `annotations.py`, `documents/audit.py`, `apps/streamlit_app.py` and `apps/codal_ui/pages/quality.*` implement packet validation, private review and paired measurement. Normal sessions cannot switch into review via widgets or URL parameters. Review runs on loopback with explicit process arguments before the normal app initializes jobs or answering state. Documents are escaped, previews are embedded locally, and annotation exports stay on disk. No review data is put into a shared Streamlit cache, upload widget or download endpoint. A trusted local operating-system account and restricted directories are still necessary. Reviewer IDs are self-declared and hashes are integrity checks, without authenticated signatures.
- The [registered thesis matrix](experiment-matrix.md), [CodalBench v4](codalbench-guide.md), [EGAR](egar.md) and evaluation rules are unchanged. B1–B6, P1, P2, A1 and exploratory E0–E3 retain their definitions and comparisons. A1 reuses P2 boundaries and omits the heading path. Nothing here evaluates method performance.

## Paired converter comparison

Same 60 source hashes and PDF page numbers as Phase 2. `metadata360` contains 360 reports and 53,399 pages. The preflight inspected 720 bounded probe pages, with zero probe errors. There were 24 text, 22 table, 14 complex and zero scanned pages in the selected sample. Strata are heuristic. The 84-report public notebook scope remains distinct.

The development subset contains the three Phase 2 examples already examined, plus nine pages ranked by the digest of `["fb-02b-split/1", source_hash, page_number]`. It has 2 text, 7 table and 3 complex pages. The remaining 48 include 22 text, 15 table and 11 complex pages. The split holds out PDFs, without establishing company independence. These are reserved diagnostics within a historic sample whose aggregate results were known. They cannot establish external or blind generalization. No QA targets or evidence excerpts were used to set conversion rules.

The development extraction and rendering code was frozen before the reserved run. The later correction concerns binding embedded line breaks to CDM offsets. A byte comparison of the extraction and rendering prefix matched the development freeze. All 60 raw geometry outputs and their conversion revisions were unchanged. The corrected CDM retains trailing newlines, so its digest and packet identity changed. The packet below is the corrected version. Two cold builds and a replay agreed. All 120 original profile observations, including the failed page, matched Phase 2.

| Profile on all 60 | Failed | Heading pages / headings | Table pages / tables | Native numeric occurrences retained | Page seconds | Worker seconds | Peak MiB |
|---|---:|---:|---:|---:|---:|---:|---:|
| Docling Native | 0 (0%) | 0 / 0 | 0 / 0 | 2,166 / 2,168 | 8.122 | 8.777 | 334.61 |
| PyMuPDF4LLM rules | 1 (1.67%) | 1 / 4 | 4 / 4 | 2,150 / 2,168 | 13.116 | 13.554 | 262.47 |
| PDF Geometry | 0 (0%) | 45 / 176 | 26 / 40 | 2,168 / 2,168 | 1.481 | 1.976 | 221.93 |

| Subset | Profile | Failed | Heading pages | Table pages | Numeric occurrences retained |
|---|---|---:|---:|---:|---:|
| Development, 12 | Docling Native | 0 | 0 | 0 | 533 / 533 |
| Development, 12 | PyMuPDF4LLM | 1 | 0 | 1 | 531 / 533 |
| Development, 12 | Geometry | 0 | 10 | 8 | 533 / 533 |
| Reserved, 48 | Docling Native | 0 | 0 | 0 | 1,633 / 1,635 |
| Reserved, 48 | PyMuPDF4LLM | 0 | 1 | 3 | 1,619 / 1,635 |
| Reserved, 48 | Geometry | 0 | 35 | 18 | 1,635 / 1,635 |

Measured on Linux CPU, Python 3.12.16, sequential fresh workers, cold receipts. Page seconds sum conversion, checkpoint and CDM construction after source reads. Worker wall time also includes source verification, reads and serialization inside the loop. Peak is process RSS high-water memory including interpreter and libraries. The whole job took about 44.65 s including preflight and export. A warm replay reused 179 receipts and retried the single failure. These short single-host timings do not predict production throughput.

Docling Slim 2.158.0, Core 2.110.0 and Parse 7.29.1 use the native pipeline. PyMuPDF4LLM 2.2 uses strict line rules with PyMuPDF 2.2, layout and OCR disabled. The newly assessed `native-line-grid/1` uses PyMuPDF 2.2 alone. Layout 2.2 and ONNX Runtime 1.32.0 are transitive dependencies of the rules setup. ONNX imports were blocked in the workers. No additional inference weights, OCR, document upload or paid service was used. Conversion ran with network syscalls denied on the audit host. Streamlit telemetry was disabled. The Windows commands below do not install an OS network filter.

### Development examples and remaining errors

- BOEING_2021_10K, PDF 99, slot 25. The rules output folded rows into the header. Geometry separated 2021 and 2020, left gaps empty and preserved parenthesized values including (90), (658) and (182). Both profiles matched all 35 numeric strings. This illustrates why numeric overlap cannot certify a table.
- AES_2015_10K, PDF 263, slot 7. The rules profile produced no native page text. Geometry produced a two-column listing. The review packet retains the failure.
- AMD_2017_10K, PDF 228, slot 41. The font-based profile recovered a title candidate. Emphasis, running headers and short labels can still be false positives.

These are developer inspections, with **zero independently reviewed pages**. Table counts include inferred grids, potentially aligned lists. Rule-based Markdown can collapse rows without losing numbers. Docling Native retained text with little structured markup. Numeric overlap is the multiset intersection per page against native PDF strings and shares an extractor with Geometry. Neither semantic correctness, numeric placement, precision, scale, unit nor period assignment follows from these counts.

## Evidence coverage and coordinates

The private native mapping reproduced the 84 PDFs, 168 distinct pages, 150 original IDs, 189 references and six original page-zero references. The original classification remained unchanged.

| Native classification | References | Complete mapped references |
|---|---:|---:|
| Exact | 3 | 3 |
| Verified structural | 63 | 63 |
| Partial | 116 | 0 |
| Page only | 7 | 0 |
| Total | 189 | 66 (34.92%) |

| Question coverage | Questions | Share |
|---|---:|---:|
| All references | 51 | 34% |
| Some references | 9 | 6% |
| No complete references | 90 | 60% |

`source-crosswalk/1.2` preserves original evidence order within each question through the evidence index. It records both the zero-based PDF index and one-based CDM page, source hash, dataset and document revisions, native and converted digests, conversion revisions, bounding boxes, block IDs, half-open character offsets and any enclosing table cell. Native lines bind to CDM blocks by identity and location. A reference can transfer only after exact span resolution and literal character round trips. Existing verified structural matches retain their whitespace/layout classification. No new fuzzy search, replacement or partial promotion occurs.

The initial binding flagged three pages where embedded line breaks could shift offsets. Separating logical converter rows from physical Markdown lines, including embedded breaks inside cells, resolved these failures without revising extraction rules. The final replay checked all **18,468 lines** and verified **2,977 position pairs**, including **973 inside inferred cells**, against the saved native and canonical documents. All 66 full quotations reassembled under the original whitespace normalization. A cell coordinate alone cannot validate a financial interpretation.

For the other 123 references, 10 lacked at least one numeric occurrence under the diagnostic tokenizer, 54 had other token or formatting differences and 59 had all tokens present but need order or discontinuity inspection. These mutually exclusive checks use that priority. They do not prove causes. An independently reviewed mapping protocol must address these gaps before evidence-dependent scoring. Retain all 150 questions. Restricting the population silently to the 51 would select on document difficulty.

### FinLFQA

| Official split | Records | Ordered paragraph slots | Blank slots retained | Derived passages | Addressable / invalid links | Verified full filings |
|---|---:|---:|---:|---:|---:|---:|
| Validation | 302 | 12,640 | 38 | 2,564 | 816 / 2 | 0 |
| Test | 706 | 28,155 | 112 | 4,421 | 2,131 / 21 | 0 |

The supplied-context contract keeps original IDs, order, malformed entries and paragraph coordinates. The derived corpus is a separate custom retrieval condition. Full-document retrieval remains disabled. No accession or complete filing identity was asserted, no paragraph was expanded into a filing and no generated code ran. Addressability does not certify attribution quality.

## Reproducibility anchors

| Item | Digest |
|---|---|
| Original sample | `75b28d244e460643fb1cd544e4e37d87b238d48acece4532c1cfadc29ec5e986` |
| Snapshot | `1cfd18928a368cc31cf5fda0024e82c9c3e19a167723c13cdbb54c0e42f11c30` |
| Frozen development geometry module | `0d6991c4b7567c37b9274a36109b4bde3858949ea13939e73b4773c584a70f24` |
| Preserved module prefix before `def logical_lines`, LF bytes | `17e25b522cf3b1cb022510be1221e809f43716aae456e68a3f4cea14b1669a56` |
| Review packet, canonical JSON digest | `b338f5d109ef5225825059da095213f6cdfd86246f4c0534257e589898484b9c` |
| Original native mapping | `b76c5d9c36c5dce38d38d162d32478281cc02817652a1148001fb258a17d7183` |
| Full private crosswalk records | `3f12d962822bde229099a36913ecde76ed0bc5e3160796675d74f4ba4d7f5c41` |
| Review ZIP, file SHA-256 | `8b6b7a676feadba94995bc2db3e1c45726bafaa34a53499c01bc63053f8dafca` |
| Redacted crosswalk ZIP, file SHA-256 | `9306565bf5a9a40a0a237cb89bf18f28a6977a94c3a1256aa703c57ef7352b21` |

`FinanceBench-Phase02B-Review.zip` contains 60 PNGs, 60 paired JSON files, the packet, timing, manifest and guide. `FinanceBench-Phase02B-Crosswalk.zip` is a separate evaluator-only derivative with a 189-row CSV, coverage report and coordinates stripped of quoted text. The full crosswalk digest applies before redaction. Exclude both archives, screenshots, PDFs, source data, caches and annotations from Git. Follow the [pinned sources and rights](external-benchmarks.md). Third-party document rights are separate from dataset terms.

## Windows PowerShell with the existing .venv

Run in a clean checkout. Stop if your local feature branch has diverged. The ordinary checkout-based UI needs the research dependencies. Reviewing the supplied packet requires no PDF installations or source download.

```powershell
git fetch origin
git switch feat/external-phase-02b-document-quality
git status --short --branch
git rev-parse HEAD
git merge-base --is-ancestor 05a9715bde2ae8897b385e543adc8592c376d279 HEAD
if ($LASTEXITCODE) { throw "Unexpected baseline" }
$py = (Resolve-Path .\.venv\Scripts\python.exe).Path
$env:PYTHONUTF8 = "1"
$env:PYTHONNOUSERSITE = "1"
$env:HF_HUB_OFFLINE = "1"
$env:OMP_NUM_THREADS = "1"
$env:OPENBLAS_NUM_THREADS = "1"
$base = Join-Path $env:LOCALAPPDATA "CodalResearch\external-v1"
$run = Join-Path $base ([guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $run -Force | Out-Null
& $py --version
& $py -m pip install -r requirements/research.lock -e .
if ($LASTEXITCODE) { throw "Dependency installation failed" }
& $py -m pip check
& $py -m ruff check .
& $py -X warn_default_encoding -m pytest -q -W error::EncodingWarning -W error::pytest.PytestUnraisableExceptionWarning
if ($LASTEXITCODE) { throw "Offline regression failed" }
& $py -m build --outdir (Join-Path $run "dist")
```

Run the following once for a new review. To resume, reuse that extracted directory and packet digest. Never replace a folder containing review history.

```powershell
$zip = Join-Path $HOME "Downloads\FinanceBench-Phase02B-Review.zip"
if ((Get-FileHash -Algorithm SHA256 $zip).Hash -ne "8b6b7a676feadba94995bc2db3e1c45726bafaa34a53499c01bc63053f8dafca") { throw "Wrong review archive" }
$private = Join-Path $run "review"
Expand-Archive -LiteralPath $zip -DestinationPath $private
$hash = "b338f5d109ef5225825059da095213f6cdfd86246f4c0534257e589898484b9c"
& $py -m codal_rag external quality-report --review-dir $private --packet-hash $hash
if ($LASTEXITCODE) { throw "Packet or annotations rejected" }
& $py -m streamlit run apps/streamlit_app.py --server.address=127.0.0.1 --browser.gatherUsageStats=false -- --review-dir $private --packet-hash $hash
```

### Streamlit checks and annotation protocol

1. Keep the evaluator archive away from the review team. Start with the numbered PNG alone for independent transcription. Use the original PDF locally for any ambiguous marks. Do not copy a converter's Markdown as a reference. A second reviewer should independently inspect the source before opening the submission.
2. Select `BOEING_2021_10K`, PDF 99. The private screenshots `Phase02B-Comparison.png`, `Phase02B-Positions.png` and `Phase02B-Review.png` show this example. In **مقایسهٔ خروجی‌ها** scroll both panels to the severance table. Switch one to Docling. In **ساختار و موقعیت** choose Geometry, table, `r4` and `c1`. Inspect the literal (90), the block interval, native line ID and bounding box. Change to heading view and inspect the path. On AES PDF 263 verify the visible failure.
3. Enter a reviewer identifier. In **ثبت ارزیابی** transcribe the page in reading order with line breaks, including visible header, footer and punctuation. Expand the structured fields. Use exact heading text plus occurrence number as each heading key and an integer level 1–6. Use a stable reference-cell identifier and preserve the original displayed value. Example cell dictionary follows.

```json
{"T1-R2-C1":{"value":"(12)","row":"r2","column":"c1","unit":"USD","scale":"million","negative":true,"period":"FY 2022","source_location":"PDF 1, table 1, row 2, column 1"}}
```

4. Use this same key to record the **observed** value, row, column, period and location for each successful converter in the supplied `outputs` object. Label the economic period independently of the numeric string. Use JSON `null` for genuinely inapplicable unit, scale, sign or period fields. Missing headings and cells have no predicted entry. Record extras under a distinct key and mark extra content. Cell metrics use source cells as denominators. Explicitly document spurious cells separately. Table-stratum pages without actual tables require an explanation. Record reading order, notes, currency, sign and scale errors even when the automatic count looks good.
5. Save a draft, then check the source-confirmation box and submit. The second reviewer must give a different identifier and a rationale to dispute or confirm unchanged labels. A dispute returns to the original author for a new version. Reviewed versions close. The application cannot prove that two individuals performed independent readings. Retain the independent first-pass notes and an adjudication log outside Git.
6. In **نسخه‌ها** export the selected page to `exports`. To import, paste that file's JSON into a matching packet and page. Invalid fields, duplicate keys, wrong versions, stale submissions, conflicting histories and self-review are rejected. Histories use append-only, parent-linked events under `annotations`. Export and back up the directory. Test writes on a disposable copy with synthetic data.
7. Re-run `external quality-report` after closing the UI. The delivered state has 60 pending and null measurements. With all 60 pages independently reviewed it emits development, reserved and overall measurements. Scientific approval still requires an external decision. Stop the review server with Ctrl+C. Start the same application without arguments for ordinary Persian workflows.

### Optional reproduction of the bounded jobs

Use the same Python 3.12 environment. The extra packages are the conversion subset of the existing locks. Reuse an already verified cache. The acquisition command downloads missing pinned upstream assets. It does not convert the corpus. Run the jobs offline after acquisition. Never combine the blinded cache with the reference-selected cache. On interrupted jobs keep the same store and use a new output directory.

```powershell
& $py -m pip install -r requirements/research.lock -c requirements/full-research.lock docling-slim docling-parse pypdfium2 pymupdf4llm psutil -e .
if ($LASTEXITCODE) { throw "Pinned PDF dependency installation failed" }
& $py -m pip check
if ($LASTEXITCODE) { throw "Dependency validation failed" }
function Invoke-CodalExternalData {
    & $py -m codal_rag external @args
    if ($LASTEXITCODE) { throw "External preparation failed" }
}
$cache = Join-Path $base "cache"
$snapshot = Join-Path $run "snapshot"
$paired = Join-Path $run "paired"
$evaluation = Join-Path $run "evaluator"
Invoke-CodalExternalData acquire --cache $cache --corpus metadata360
Invoke-CodalExternalData import --cache $cache --corpus metadata360 --output $snapshot
Invoke-CodalExternalData documents --cache $cache --corpus metadata360 --snapshot $snapshot --output (Join-Path $run "inventory")
Invoke-CodalExternalData quality --cache $cache --snapshot $snapshot --store (Join-Path $base "02b-quality") --output $paired
Invoke-CodalExternalData crosswalk --cache $cache --snapshot $snapshot --store (Join-Path $base "02b-crosswalk") --output $evaluation
```

Check the reported identities against the table above. Rendering or platform differences can change a packet digest. Investigate differences and approve a distinct version before using its independently recorded digest. Do not silently substitute a computed hash or transfer reviews to changed pages.

## Measurement rules and proposed scientific gate

The annotation reports compute pooled heading precision, recall and F1 from matching occurrence keys, level accuracy on matched keys, character edit distance divided by source characters, exact cell value, row, column and joint alignment, unit, scale, sign agreement, negative-only preservation, period and source-location agreement. CER includes converter formatting as the raw output is compared with transcription. All applicable source labels remain in denominators when output is missing. Zero denominator yields null. A failed page has empty predictions. The conversion failure rate and resource measurements above are automatic. **All human accuracy measurements are unavailable.**

These proposed thresholds require agreement before annotation results are opened. They are project proposals without empirical validation.

- Require two-person review of all 60 pages, resolved disputes, independent verification of sensitive examples and reported denominators by stratum. Add separately approved, independent scanned and adjacent-page cases before extending claims to those layouts. Do not tune against the 48 reserved pages.
- On the reserved subset propose heading precision, recall and F1 at least 0.90 each, matched-level accuracy at least 0.90, CER at most 0.02 and exact cell value and joint alignment at least 0.98. Require at least 0.99 for applicable units, scale and periods, full negative preservation and source-location agreement, zero unexplained critical sign, scale or period errors and zero unhandled conversion failures. Missing denominators cannot pass a gate. Report uncertainty at document level, review false-positive tables and test sensitivity to formatting before ranking. Small samples may require additional independent validation.
- Require explicit decisions for the remaining 123 references, including double review of any proposed correction without overwriting original labels. Predeclare evidence eligibility and missingness by question. No accuracy or retrieval score can be inferred from coordinate round trips. Resolve contradictory filing metadata without answer-driven selection.
- Before Phase 3 obtain engineering acceptance, a scientific profile decision, a reviewed coverage policy, a resource and rights plan, and explicit authorization for each expansion. Keep FinLFQA full-document retrieval disabled until original filings are independently linked. No corpus conversion, retrieval experiment, final scoring, generated-code execution, model run or merge is authorized by this document.
