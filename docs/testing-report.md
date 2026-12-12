# Verification record

|Scope|Observed result|Interpretation|
|---|---|---|
|Original a06f82a, Linux CPython 3.12.16|177 passed, 2 external deselected. Ruff passed|Baseline|
|Unit suite after implementation|167 passed|Deterministic software checks|
|Integration suite after implementation|33 passed, 3 external deselected|Temporary files, synthetic documents, offline UI, FAISS, fake clients and CLI|
|[GitHub Actions 48982827253](https://github.com/hhhesssammm/Codal_RAG_LLM/actions/runs/48982827253) at 2b58705|Ubuntu and Windows each passed 200 tests, 3 deselected, Ruff and package build|Python 3.12 using the lightweight lock|
|Separate targeted converter check on Linux|One passed with PyMuPDF4LLM 2.2, two-page synthetic PDF|Adapter page identity only|
|Actual Codal documents, embeddings and API evaluation|No run|No claim about quality or superiority|

Initial Windows CI exposed a scripts-directory assumption and a test guard blocking the asyncio loopback self-pipe. Both were fixed before the recorded passing run. The real PyMuPDF4LLM smoke test exposed page_number versus page and passed after the mapping fix. A lightweight lock was installed separately. The heavier optional lock was resolved without downloading weights or validating all accelerators.

## Reproduce from a configured checkout

```bash
python -m pytest -q tests/unit
python -m pytest -q tests/integration
python -m pytest -q -m external tests/integration/test_external.py::test_converter_page_identity
python -m ruff check .
python -m build
```

The converter test requires PyMuPDF4LLM. Cached encoder and live API tests are separately opt-in via `CODAL_RUN_MODEL_TESTS` and `CODAL_RUN_API_TESTS`. Live calls may incur fees. They are smoke checks, independent from the scientific study.

## Coverage map

|Risk|Checks|
|---|---|
|Normalization, signs, units, inconsistent periods/basis, division by zero|test_normalization, test_financial, test_egar|
|Source intervals, repeated blocks, versions, multi-chunk coverage, alternative sets, wrong period, invalid citations and missing support|test_documents, test_protocol, test_research|
|Wrong company, isolation, duplicate edits, draft provenance and freeze|test_studio, test_protocol|
|B4 fallback, 30-candidate cap, B5 isolation and reuse, table rows, P2/A1 identical source fields|test_methods|
|Control abstention, partial answers, complementary hits, saturation, duplicate evidence, limits, timeout and provider failure|test_research, test_egar, test_adaptive_v3|
|Checkpoints, failed attempts, hash and artifact drift, blinded packets, duplicate claims, diagnostic isolation|test_thesis|
|Existing and new UI navigation, downloadable evaluations and claim source views|test_studio_ui, test_streamlit, test_intelligence_ui, test_egar_pipeline|

These tests exercise software contracts. A stubbed provider is incapable of validating Persian entailment or a gain in financial question answering.
