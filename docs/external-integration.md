# Phase 03 · Unified benchmark laboratory

The laboratory provides read-only inspection and offline engineering checks. Only the built-in fictional examples can enter the new trial commands. There is no flag for real inference, scoring or held-out execution. The original CodalBench study entry points, freeze rules, comparisons and separate private conversion review remain in place.

## Conditions and measured inventory

| Condition | Inputs checked from existing snapshots | Phase 03 boundary |
|---|---|---|
| CodalBench thesis | Native v4 snapshot, split and version checks. Persian structured Markdown fixture | Registered development inspection and synthetic checks. Native thesis validation remains authoritative. |
| FinanceBench shared | The same 150 public IDs in `notebook84` and `metadata360`. Separate inventories of 84 and 360 source identities | Aggregate inspection. Independent structured Markdown accepted for inspection. Scientific representation approval pending. No question-to-document routing hint. |
| FinLFQA supplied | 302 validation and 706 test IDs. Respectively 38 and 112 blank paragraph slots retained | All ordered slots from both companies go directly to the answer prompt. Validation preflight only on real records. No retrieval, metadata generation, EGAR or passage ranking. |
| FinLFQA derived | Same splits, independent pools of 2,564 and 4,421 unique nonblank ticker/text pairs | Custom retrieval. Validation inspection and separate synthetic retrieval. No per-question pool restriction. |
| Other conditions | Public restricted-document grant unavailable. Original FinLFQA filings unverified | Restricted, full-filing and oracle modes locked. No access to oracle evidence through the laboratory. |

These are inventory counts. Multiple views share questions. No trial was run on benchmark questions. The importer continues to preserve original schemas, private annotations and unresolved defects. The previous FinanceBench evidence audit verified 66/189 references and complete coverage for 51/150 questions. No new evidence certification was performed.

## Implementation and scientific controls

- `benchmark.integration.Selection` validates a dataset, track, split and corpus. `benchmark.catalog` reads only the selected external `runtime` files. It checks bytes against the packaged [integration YAML](../src/codal_rag/benchmark/integration.yaml) before parsing, enforces exact public keys, and retains integer or string original IDs. Use a fresh release review if a pin fails. Never regenerate trusted pins from a suspect local snapshot.
- The CodalBench import boundary validates the native snapshot and projects questions and CDM fields onto an allowlist. Keep raw inputs, evaluation records, overlap labels, review packets and annotations outside the runtime directory. Use filesystem permissions to isolate them. In-process field checks do not provide OS access control.
- Optional FinanceBench `inspect --markdown FILE` reads a JSON array covering the selected pool exactly once. Each entry contains `pdf_sha256` matching the independent inventory, `markdown` and `metadata` with `document_id` matching the inventory name and `document_version`. Public company, symbol, company ID, aliases, financial year and period may be supplied using the names in `catalog.PUBLIC_FIELDS`. Omit unknowns. Use independently prepared source content only. A matching PDF identity does not certify Markdown accuracy or provenance. The shared CDM preserves real heading paths and source spans without inventing PDF pages.
- `benchmark preview` builds trusted synthetic inputs, then uses the existing experiment manager, indexes, chunker, FAISS, BM25, RRF, routing, reranker interface, context packing, financial checks and EGAR loop. The supplied branch bypasses the index. Hash embeddings, mock generation, lexical reranking and scripted evidence gaps exercise interfaces. The byte estimate is a conservative development counter. Context over budget is reported whole and never silently truncated. A validation preflight on ID 0 preserved 12 and 18 slots and exceeded the fixture budget. Real tokenizer fit remains unknown.
- The trial manifest binds runtime identity, language, protocol and prompt hashes, input hashes, method family, settings and service identities. Shared metadata caches use split/corpus and provider hashes. Checkpoints verify raw record identity and digests before reuse. Use a new run directory per configuration. For interruption, remove a caller-created `CANCEL` marker and repeat the same command with `--resume`. Completed runs cannot be resumed.
- English generation, metadata and verification prompts use the shared response contracts. Routing handles literal names, tickers, Gregorian years and comparisons. Arithmetic checks preserve accounting negatives, currency and scale, distinguish bare `$` from USD, and reject incompatible units. No exchange-rate conversion or inference of missing fiscal periods. Ambiguous aliases, table associations and implicit date ranges still require validation. Persian prompts remain the default.

### Method applicability and planning

All nine primary methods (`B1–B6, P1, P2, A1`) and four exploratory methods (`E0–E3`) retain their registry definitions. P2 and A1 reuse identical chunk boundaries. A1 omits the heading path. Exploratory EGAR stays separate from primary comparisons. Retrieval-only mode stops after initial ranking and packing, before answering or adaptive search. B5 can still prepare synthetic semantic metadata.

Derived passages support `B1, B2, B3, B5` in the fixture. B4 requires a public company identity and report year. B6, P1, P2, A1 and the E series require document structure and financial metadata that the passage release lacks. Supplied context uses its own `supplied-context` mode. It is ineligible for all retrieval arms.

| Planning envelope, five repetitions | Primary | Exploratory | Total |
|---|---:|---:|---:|
| FinanceBench, 150 | 6,750 | 3,000 | 9,750 |
| FinLFQA test, 706 | 31,770 | 14,120 | 45,890 |
| Total | 38,520 | 17,120 | 55,640 |

These conditional slots assume a single suitable retrieval condition per dataset. **Zero real trials are executable.** The 302 validation records have zero planned repetitions here. Official supplied-context, additional corpus and oracle runs have separate zero allocations. Before execution, register the actual eligible matrix, any separate tracks, exclusions and budgets. Never fill unsupported cells with redefined methods.

## Windows PowerShell

Use the existing Python 3.12 environment from the repository root. No new package, conversion dependency, model download or credential is required for previews in an up-to-date research environment.

```powershell
git fetch origin
git switch feat/external-phase-03-benchmark-integration
git status --short --branch
git rev-parse HEAD
git merge-base --is-ancestor 655d112ea0c6b8e77bc6a63e733aed15459c90af HEAD
if ($LASTEXITCODE -ne 0) { throw "Unexpected baseline" }
$py = ".\.venv\Scripts\python.exe"
$env:PYTHONUTF8 = "1"
$env:PYTHONNOUSERSITE = "1"
$env:OMP_NUM_THREADS = "1"
$env:HF_HUB_OFFLINE = "1"
& $py -m pip check
& $py -m ruff check .
& $py -X warn_default_encoding -m pytest -q -W error::EncodingWarning -W error::pytest.PytestUnraisableExceptionWarning
& $py -m codal_rag benchmark plan
$base = Join-Path $env:LOCALAPPDATA ("CodalResearch\phase03\" + [guid]::NewGuid().ToString("N"))
& $py -m codal_rag benchmark preview --dataset financebench --track financebench.shared --split OPEN_SOURCE --corpus notebook84 --methods B2 P2 A1 E3 --retrieval-only --runs "$base\shared"
& $py -m codal_rag benchmark preview --dataset finlfqa --track finlfqa.supplied-context --split validation --methods supplied-context --question-id 0 --runs "$base\context"
& $py -m codal_rag benchmark preview --dataset finlfqa --track finlfqa.derived-passages --split validation --methods B2 B3 B5 --runs "$base\derived"
& $py -m streamlit run apps/streamlit_app.py --server.address=127.0.0.1 --browser.gatherUsageStats=false
```

Open **آزمایشگاه پژوهش → مجموعه‌های پژوهشی** and select **نمونهٔ مصنوعی**. Compare P2 and A1 source spans on the shared fixture. Select EGAR separately and clear **فقط بازیابی اولیه** for mock follow-up searches. Switch to FinLFQA and inspect blank slots, the derived B2 option and the reason P2 is disabled. Streamlit discards the temporary run after inspection. Use the CLI to retain checkpoints.

For registered data, point `CODAL_BENCHMARK_RUNTIME` at the public `runtime` subdirectory of an existing [Phase 01 import](external-benchmarks.md). The following optional example acquires dataset inputs without PDFs. Omit acquisition and import when reusing an existing snapshot.

```powershell
$cache = Join-Path $env:LOCALAPPDATA "CodalResearch\external-v1\cache"
& $py -m codal_rag external acquire --cache $cache --corpus none
& $py -m codal_rag external import --cache $cache --corpus none --output "$base\snapshot"
$env:CODAL_BENCHMARK_RUNTIME = "$base\snapshot\runtime"
& $py -m codal_rag benchmark inspect --dataset finlfqa --track finlfqa.supplied-context --split validation --question-id 0 --runtime $env:CODAL_BENCHMARK_RUNTIME
& $py -m codal_rag benchmark inspect --dataset finlfqa --track finlfqa.derived-passages --split test --runtime $env:CODAL_BENCHMARK_RUNTIME
```

Use `benchmark inspect --dataset financebench --track financebench.shared --split OPEN_SOURCE --corpus notebook84 --runtime PATH` with the matching inventory, or `benchmark inspect --dataset codalbench --track codalbench.thesis --split development --snapshot FILE` for a registered native snapshot. Evaluation splits are aggregate-only in the CLI and locked in the UI.

### Configuration and secrets

Keep scientific controls in versioned YAML. The [example environment file](../.env.example) lists the optional private startup keys. Explicit loading uses literal UTF-8 assignments, optional outer quotes and full-line comments. No command execution, interpolation, automatic discovery or override of shell values. Use the following only if you have prepared a private `.env`. Restart Streamlit to apply file changes.

```powershell
& $py -m codal_rag --env-file .env config
& $py -m streamlit run apps/streamlit_app.py --server.address=127.0.0.1 --browser.gatherUsageStats=false -- --env-file .env
```

Normal precedence remains defaults, YAML in order, environment, then explicit application overrides. The benchmark fixture uses its pinned YAML independently of app credentials and live model overrides. Offline tests clear `CODAL_*` and `OPENAI_*` before each test. Private review runs in a separate process as before.

## Next decision

Phase 03 engineering was subsequently accepted. [Phase 04](external-metrics.md) covers track-specific metric and denominator rules, an ID-keyed FinLFQA evaluator with tests for missing, shuffled and invalid predictions, and isolation of evaluation-only inputs. Keep generated-code metrics disabled. Representation approval, additional evidence verification and filing identification are separate prerequisites for the affected scientific runs. See the [phase log](external-phase-log.md).
