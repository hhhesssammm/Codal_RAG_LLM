# External financial benchmarks • Phase 1

This is a data import and integrity interface. It runs no answering pipeline, model, evaluator or generated calculation. See the [phase log](external-phase-log.md) for measured coverage, limitations and the approval boundary.

## Windows PowerShell reproduction

Start in a clean checkout of this repository with Python 3.12. This example uses a new virtual environment, a persistent local cache and a new snapshot directory for each invocation. It does not need a model key. Install dependencies and acquire the public benchmark files while online. The import and default test commands work offline after setup.

```powershell
git fetch origin feat/external-financial-benchmarks
git switch feat/external-financial-benchmarks
git status --short --branch
git rev-parse HEAD
git merge-base --is-ancestor 08db5dd0cdbb8eda9db1810c9ff213c5f0679571 HEAD
if ($LASTEXITCODE -ne 0) { throw "Unexpected baseline" }

$env:PYTHONUTF8 = "1"
$env:PYTHONNOUSERSITE = "1"
$env:HF_HUB_OFFLINE = "1"
$env:OMP_NUM_THREADS = "1"
py -3.12 -I -m venv .venv
$python = Join-Path (Get-Location) ".venv\Scripts\python.exe"
& $python -m pip install -r requirements/research.lock -e .
& $python -m pip check
& $python -m ruff check .
& $python -m pytest -q tests/unit/test_external_data.py tests/integration/test_external_import.py
& $python -X warn_default_encoding -m pytest -q -W error::EncodingWarning -W error::pytest.PytestUnraisableExceptionWarning
& $python -m build

$base = Join-Path $env:LOCALAPPDATA "CodalResearch\external-v1"
$cache = Join-Path $base "cache"
$run = Join-Path $base ([guid]::NewGuid().ToString("N"))
foreach ($pool in @("notebook84", "metadata360")) {
    $out = Join-Path $run $pool
    & $python -m codal_rag external acquire --cache $cache --corpus $pool
    if ($LASTEXITCODE -ne 0) { throw "Acquisition failed" }
    & $python -m codal_rag external import --cache $cache --corpus $pool --output $out
    if ($LASTEXITCODE -ne 0) { throw "Import failed" }
    Get-Content -Raw -Encoding UTF8 (Join-Path $out "private\integrity.json") | ConvertFrom-Json
}
```

The Python commands are the same in an activated Linux environment. For example, from the checkout run the following with a fresh destination.

```bash
python -m codal_rag external acquire --corpus notebook84 --cache ../ext-cache
python -m codal_rag external import --corpus notebook84 --cache ../ext-cache --output ../ext-84
```

- Both commands require an explicit corpus. Use `none` for the five data files without PDFs. Every choice includes both original FinLFQA splits. No implicit download occurs during import.
- Cache objects use `objects/<sha256>`. Verified files are reused across pools. A partial transfer cannot replace a cached object. Repeating acquisition resumes by verified object. A bad object fails by default. Add `--repair` to acquisition to fetch and verify a replacement. Preserve raw bytes for audit.
- Use separate cache and snapshot paths. Import refuses an existing output and stages files in a temporary directory. Missing selected PDFs are reported, and export of an incomplete shared corpus is withheld. A checksum mismatch aborts import. A missing data file requires acquisition.
- Keep the entire cache and snapshot outside Git. Only release the chosen runtime namespace to an answering process. Raw files, diagnostics and answer keys must remain in the researcher's private workspace. Filesystem access control is the operator's responsibility.

## Source and licensing register

The [registry](../src/codal_rag/benchmark/external/registry.py) binds names, releases, language, official splits, answer formats, annotation sources, rights and tracks. Acquisition uses the pinned [source file hashes](../src/codal_rag/benchmark/external/acquisition.py) and the [360-entry document inventory](../src/codal_rag/benchmark/external/financebench-pdfs.json). Every import records the exact source URLs and SHA-256 values in its private manifest.

| Release | Primary source | Published dataset terms |
|---|---|---|
| FinanceBench | [GitHub](https://github.com/patronus-ai/financebench/tree/cc39aeb4afdf33909ee1412188bf89035950c2eb) · [Hugging Face](https://huggingface.co/datasets/PatronusAI/financebench/tree/e04404e3a97f69f79c14d42f24981a1c9c3bcd18) | [Islam et al., 2023](https://arxiv.org/abs/2311.11944). The dataset card specifies [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/). Credit the authors and source, link the license, identify modifications and observe the noncommercial limit. |
| FinLFQA | [GitHub](https://github.com/yitaoLong/FinLFQA/tree/df46eff0d5cf4247acb9485fe9754bf2d288a168) · [Hugging Face](https://huggingface.co/datasets/Dragongon/FinLFQA/tree/22900e97366d0b977b6f37863486bc9828e5bdc0) | [Long et al., 2025](https://aclanthology.org/2025.findings-emnlp.908/). The dataset card specifies MIT. Preserve applicable copyright and permission notices and verify their scope before redistribution. |

Neither pinned upstream code tree provided a standalone license in Phase 0. No upstream implementation is vendored or executed. Review code reuse independently. The dataset tags do not establish redistribution permission for the original filings or third-party content. This project publishes file metadata, hashes and synthetic fixtures only.

## Data flow and isolation

`external-data/1.0` lives inside `codal_rag.benchmark.external`. It reuses the project CLI, JSON persistence, deterministic digest and package fingerprint. It has no separate retrieval engine. CodalBench retains its question, single-company, split, registration and validation rules. Never pass an external snapshot to the thesis runner. The [unified laboratory](external-integration.md) checks public runtime files against versioned SHA-256 pins before inspection.

| Boundary | Data contract |
|---|---|
| Cache | Original unmodified response bytes, including both FinanceBench source files, merged mirror, both FinLFQA files and selected PDFs. No answering process should have general cache access. |
| Private records | Identity is benchmark, HF data revision, original split and original ID. The registry also binds the Git revision. Preserve a list of raw objects, with parsed context and clauses, original periods, references and integrity flags alongside them. No renumbering or rewriting. |
| Private inventory | All 361 metadata rows grouped by the original filing name. Record all periods, active membership, verified availability, pinned hash and page count. Unselected means outside the chosen pool. Empty FinLFQA original IDs and periods express unknown provenance. |
| Private analysis | `integrity.json` contains aggregate counts. `overlap-labels.json` retains per-test intersections. `manifest.json` records output hashes, scope, revision, acquisition metadata, package fingerprint and capabilities. The manifest digest excludes its own hash. |
| Public question | Explicitly project benchmark, revision, split, original ID, question and track. Each track below adds only its permitted inputs. Projection never serializes a private record or its flags. Invalid public identity or context prevents exporting the affected split. |

### Track boundaries

| Setting | Permitted input and boundary |
|---|---|
| FinanceBench shared | `runtime/financebench.shared/<pool>` contains question records with a common pool name and an independent name/hash inventory. A trusted corpus builder may resolve exactly those PDF hashes. Never join question keys to the private target filing. |
| FinanceBench restricted | `project` requires a separate `PublicScope` grant for that exact identity and corpus from an explicit user input or declared public condition. The caller must attest the provenance. No automatic restricted export or fallback from a reference document. |
| FinLFQA supplied | `runtime/finlfqa.supplied-context/<split>` preserves ticker order and every paragraph position, including blanks. The answer stage has no knowledge list. Only explicit attribution or iterative projections can add the supplied candidate list. Reference knowledge labels remain private. |
| Derived retrieval | `runtime/finlfqa.derived-passages/<split>` contains question-only tasks and a separate pool of unique nonblank exact ticker/text pairs, keyed by namespace, revision and split. There is no task-to-passage key. The original context remains intact. |
| FinLFQA full documents | Disabled. Resolve the original filings independently before considering this track. A set of passages cannot establish a full filing. |
| Oracle | Registered as a private diagnostic only. The runtime projector rejects it. No oracle or generated-code path is enabled. |

Do not send private answer, rationale, category, topic, gold document, reference code, numerical values, gold evidence, overlap labels or flags to an indexer, enricher, generator, router or EGAR. Answering components are outside this phase.

### Interpretation

- FinanceBench uses its public `OPEN_SOURCE` subset label. Preserve string IDs, zero-based page references and the upstream evidence field `doc_name`. A resolved page is insufficient to identify canonical one-based source spans.
- FinLFQA uses integer IDs in validation (0–301) and test (302–1007). Supplied paragraph indices are zero-based. The private join validates split, revision and identity, rejects duplicates, unknown IDs and wrong subsets, and retains missing predictions as null in the requested order.
- The [published lookup](https://github.com/yitaoLong/FinLFQA/blob/df46eff0d5cf4247acb9485fe9754bf2d288a168/utils/evaluate_utils.py#L115-L143) indexes a context list by original ID. Under the pinned test release 404 lookups point elsewhere and 302 exceed the list. The proposed Phase 4 correction is `finlfqa-id-aligned/1`. No evaluator compatibility claim or scoring implementation is included.
- Structural validity checks identities, question and reference form, context, annotation shape, inference links and evidence bounds. Document availability, paragraph mappability, knowledge string overlap and metric-specific prerequisites are recorded independently. Unsupported annotations remain in the raw object. A flag can invalidate one measure while preserving inputs for another.
- A metric count means its data inputs are present under these checks. It does not establish semantic correctness, grant an execution permission, change the official denominator or constitute a benchmark score. No row is declared fully evaluable in this phase.
