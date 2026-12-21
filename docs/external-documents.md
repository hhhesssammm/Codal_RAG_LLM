# Phase 2 · External document processing

The [phase log](external-phase-log.md) records the release, measured results, exceptions and approval boundaries. The [Phase 1 guide](external-benchmarks.md) specifies licensing, dataset hashes, corpus definitions and runtime scopes.

## Windows PowerShell

Use a clean checkout and Python 3.12. Keep generated data on a private local volume. Use a short root on Windows if long paths are disabled. The second environment selects just the PDF dependencies from the existing universal constraints. Installing all of full-research.lock would also request unrelated model dependencies.

```powershell
git fetch origin feat/external-financial-benchmarks
git switch feat/external-financial-benchmarks
git pull --ff-only origin feat/external-financial-benchmarks
git rev-parse HEAD
git merge-base --is-ancestor 8b9eca5777e3129d89db9c5a7142d03ebddcceee HEAD
if ($LASTEXITCODE -ne 0) { throw "Unexpected history" }

$env:PYTHONUTF8 = "1"
$env:PYTHONNOUSERSITE = "1"
$env:HF_HUB_OFFLINE = "1"
$env:OMP_NUM_THREADS = "1"
$env:OPENBLAS_NUM_THREADS = "1"
$base = Join-Path $env:LOCALAPPDATA "CodalResearch\external-v1"
$cache = Join-Path $base "cache"
$store = Join-Path $base "conversions-v1"
$run = Join-Path $base ([guid]::NewGuid().ToString("N"))
$test = Join-Path $base "tests-p2"
$tools = Join-Path $base "pdf-p2"
py -3.12 -I -m venv $test
py -3.12 -I -m venv $tools
$python = Join-Path $test "Scripts\python.exe"
$pdf = Join-Path $tools "Scripts\python.exe"
& $python -m pip install -r requirements/research.lock -e .
if ($LASTEXITCODE) { throw "Offline dependencies failed" }
& $pdf -m pip install -c requirements/full-research.lock docling-slim docling-parse pypdfium2 pymupdf4llm -e .
if ($LASTEXITCODE) { throw "Conversion dependencies failed" }
& $pdf -m pip check
& $python -m pip check
& $python -m ruff check .
& $python -m pytest -q tests/unit/test_external_documents.py tests/integration/test_external_import.py
& $python -X warn_default_encoding -m pytest -q -W error::EncodingWarning -W error::pytest.PytestUnraisableExceptionWarning
if ($LASTEXITCODE) { throw "Regression failed" }
& $python -m build

function Invoke-ExternalData {
    & $pdf -m codal_rag external @args
    if ($LASTEXITCODE) { throw "External data command failed" }
}
foreach ($pool in @("notebook84", "metadata360")) {
    Invoke-ExternalData acquire --cache $cache --corpus $pool
    $snapshot = Join-Path $run "raw-$pool"
    Invoke-ExternalData import --cache $cache --corpus $pool --output $snapshot
    Invoke-ExternalData documents --cache $cache --corpus $pool --snapshot $snapshot --output (Join-Path $run $pool)
}
$source = Join-Path $run "raw-metadata360"
$audit = Join-Path $run "audit"
$mapping = Join-Path $run "mapping"
Invoke-ExternalData paired-audit --snapshot $source --cache $cache --corpus metadata360 --store $store --output $audit
Invoke-ExternalData map-evidence --snapshot $source --cache $cache --corpus metadata360 --output $mapping
Get-Content -Raw -Encoding UTF8 (Join-Path $mapping "private\manifest.json") | ConvertFrom-Json
Start-Process (Join-Path $audit "private\index.html")
```

Setup and acquisition need network access. Run subsequent processing offline. No keys or model downloads are required. The audited Linux runs also blocked network sockets and ONNX Runtime imports at the process boundary. The commands above select the same non-ONNX profiles. They do not configure a Windows firewall. Never opt into the default layout engine in this protocol. CI tests the synthetic contracts on Windows. The real sample measurements in the log were made on Linux.

To resume an interrupted audit use the same store and a fresh output directory. Successful pages are revalidated. Failed pages are retried. A damaged receipt or object halts processing. Preserve it for investigation and use a new store after review. Do not edit the initial output. The pinned sample digest prevents switching subsets or silently accepting platform drift.

## Architecture and access boundaries

| Component | Contract |
|---|---|
| `benchmark/external/sources.py` | Recreate the Phase 1 manifest and all expected outputs from verified cache bytes. Check release, membership, file list, hashes and source identity. Accept the two recognized Phase 1 snapshots or a snapshot reproduced by this package. Refuse missing selected files, extra artifacts, symlinks inside the snapshot and drift. |
| `documents/ingestion.py`, `documents/canonical.py` | An external constructor on Archive reuses the ordinary CDM. Codal notice registration, type, split and amendment checks are unchanged. Stable identity uses source, revision, page, converter revision, page-local position and text. Raw page output and the canonical Markdown are both retained. Each block has a normalized matching view. |
| `benchmark/external/conversion.py` | A receipt under the source hash binds original page, adapter, dependency versions and settings to a separately hashed Markdown object. Namespaces share converter bytes only. Each CDM receives its own inventory metadata. Reviewed corrections are append-only and bind prior digest, reviewer, rationale, revision and original conversion. No correction was applied. |
| `benchmark/external/processing.py`, `commands.py` | Jobs publish completed directories atomically. The private manifest records source release, snapshot hash, UTC processing boundaries, implementation fingerprint and output hashes. Original upstream acquisition times are unavailable in the Phase 1 cache. |
| `benchmark/external/sampling.py`, `review.py`, `documents/audit.py` | The deterministic probe and sample use PDF content only. Both engines process the same original page numbers. The review packet and visual comparison remain private. The external report calls the existing aligned audit, retains missing denominators and cannot approve a Codal study. |
| `documents/locations.py`, `benchmark/external/evidence.py` | Evaluation-only PDF lines carry original order, page coordinates, line boxes and raw text. CDM span and resolve use the existing evidence identity in `evaluation/spans.py`. No method-specific chunks exist in this step. |

Distribute only the relevant subdirectory of `documents` output under `runtime/`. Never grant an answering process the conversion store, verification cache, review packet, private manifest, mapping directory or attribution links. Filesystem permissions are the operator's responsibility. The ingestion inventory is independent of task targets. It contains publisher metadata and no per-question keys. A stable publisher document name and Git revision identify the source PDF, without asserting a regulator accession. Published report year is separate from verified fiscal period, ticker, filing date and accession, which remain unknown here. All metadata rows survive, including both contested years. No converted pages are approved for answering.

Supplied slots are identified by track, dataset revision, split, original record, ticker, ordinal and text. Blank slots retain their positions. The separate derived collection contains only ticker, passage ID and block, with no question links or inferred locations. Its identifiers depend on split and passage content. Private clause joins preserve the original coordinate tree, including malformed entries. An invalid link count describes occurrences, including null list placeholders. It is not a count of defective questions.

### Evidence contract

The mapping job reads only the referenced pages in a private process. It never writes to the paired conversion store. PDF page index zero becomes page one. Each candidate or resolved span has a versioned block identity and half-open Unicode offsets. Recompute the page digest, then resolve each span against the corresponding `private/source-pages/<digest>.json`. A physical PDF location and a candidate converter's Markdown offsets are different coordinate spaces. Do not reuse the former as retrieval labels for the latter without an audited crosswalk.

- **Exact** requires a unique literal single span. **Verified structural** requires an unambiguous full quotation after whitespace collapse, possibly across source blocks or complete cells. Search both native order and the defined geometric row order where bounding boxes exist. Deduplicate identical coordinates. Original characters, signs, numeric punctuation, currencies and scales remain intact.
- **Partial** retains a unique literal line fragment of at least 32 characters as a review candidate only. **Ambiguous** retains competing complete positions. Neither yields approved spans.
- **Page only** retains a known page with no acceptable match. **Unresolved** identifies an unavailable or invalid page or quotation. No fuzzy score is accepted as evidence. Structural verification describes a positional text check and carries no semantic judgment.

## Review and measurements

Extract the private review archive and open `index.html`. Use the source images alone for first-pass transcription. Keep a second copy of `annotations.json` for alignment. The packet excludes answer keys. It includes rendered report excerpts and is for private review only. The source URL for each page is recoverable from the conversion metadata. Underlying report rights are separate from dataset and code licenses.

1. For each page transcribe the reference text in reading order. Record exact heading labels and integer levels. Use consistent occurrence suffixes for duplicates. Provide a cell dictionary with shared IDs for corresponding items. Include `value`, `row`, `column`, `unit`, `negative`, `period` and `source_location`. Assign null to inapplicable optional attributes. Preserve original signs, negative parentheses, scale, percentage, per-share terms, multi-period columns, repeated headers, continuation evidence and footnotes. A table-proxy page with no real table needs a documented `no_table_reason`.
2. Annotate each successful raw converter output independently, keeping the provided text, conversion digest and sample IDs. Include missing, shifted, merged and extra cells in the review notes. Record supported error codes in `errors`. Do not fill missing text from the source. Never convert an unsuccessful output into a reviewed success.
3. A different reviewer reconciles discrepancies. Set `annotator`, `reviewer`, `annotation_version`, `reviewed_at` and finally `human_reviewed`. Keep the prior file. Only after actual review may the following command be used with the corresponding packet digest.

```powershell
$review = Join-Path $audit "private"
$hash = "faa13bc1b0c10619a9128b6d2dc477b5139415c06e6556c5ab18f6cc9fd4e8ec"
Invoke-ExternalData audit-review --packet (Join-Path $review "packet.json") --annotations (Join-Path $review "reviewed.json") --packet-hash $hash --output (Join-Path $run "review-v1.json")
```

The existing measures include micro heading F1, level accuracy conditional on matched headings, Unicode CER including Markdown formatting, cell value, row, column, joint alignment, unit, negative sign, period and cell source location. The external report adds page failure rate. Missing output is counted against the reference. Extra cells should be inspected separately as the aligned cell measure uses reference denominators. An independent scientific decision remains required even after measurement. Never promote this report into a benchmark score or unreviewed full-corpus conversion.
