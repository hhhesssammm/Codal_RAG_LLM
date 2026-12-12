# Phase log and changed files

Each linked commit includes its file diff. Test counts below are focused runs at the time of each change. See [final verification](testing-report.md) for final counts.

## Phase 0

Audited the accepted text and repository before code changes. 177 tests passed on Linux with 2 opted out.

[92fe775](https://github.com/hhhesssammm/Codal_RAG_LLM/commit/92fe7755504f0faf4d0ab1ef3fc24db7f17833a2) · `docs/proposal-alignment.md` · `docs/repository-audit.md`

## Phase 1

Replaced gold scope in legacy runs, isolated BM25 statistics and separated grounded and semantic decisions. Added span and token contracts. 19 selected offline checks passed. Legacy textual annotations still use compatibility matching. The v3 runner will consume the new contracts.

[bc184a3](https://github.com/hhhesssammm/Codal_RAG_LLM/commit/bc184a37474b277de5cb0aff7b1d54d78b51de90) · `docs/phase-log.md` · `src/codal_rag/evaluation/benchmark.py` · `src/codal_rag/evaluation/research_metrics.py` · `src/codal_rag/evaluation/spans.py` · `src/codal_rag/extraction/tokens.py` · `src/codal_rag/pipelines/research.py` · `src/codal_rag/retrieval/engine.py` · `tests/unit/test_protocol.py`

## Phase 2

Added original archive and page and cell coordinates before chunking. 10 document, parser and normalization tests passed. Real converters and the 60-page sample remain untested.

[b8d91c7](https://github.com/hhhesssammm/Codal_RAG_LLM/commit/b8d91c7d8b30a09ae7577adc986d987a1c007e14) · `docs/phase-log.md` · `src/codal_rag/documents/__init__.py` · `src/codal_rag/documents/audit.py` · `src/codal_rag/documents/canonical.py` · `src/codal_rag/documents/ingestion.py` · `tests/unit/test_documents.py`

## Phase 3

Per-claim references, public question projection, review transitions, import downgrade and immutable snapshot hashes. 11 selected checks passed. Studio UI follows in phase 8. No real annotations.

[612f3a5](https://github.com/hhhesssammm/Codal_RAG_LLM/commit/612f3a5b0162bd26b4fbf87cccfda00ea60744c2) · `docs/phase-log.md` · `src/codal_rag/benchmark/__init__.py` · `src/codal_rag/benchmark/schema.py` · `src/codal_rag/benchmark/store.py` · `tests/unit/test_studio.py`

## Phase 4

Reused exact FAISS, BM25, RRF and encoder adapters. Added nine registered methods and shared fixed/structured boundaries. 40 selected tests passed after increasing a synthetic budget that could not hold a table row. Live encoder, Jina and B5 calls pending.

[39682cf](https://github.com/hhhesssammm/Codal_RAG_LLM/commit/39682cfba6135407eba4fc41a056da2141c3104e) · `docs/phase-log.md` · `src/codal_rag/chunking/mapped.py` · `src/codal_rag/experiments/__init__.py` · `src/codal_rag/experiments/registry.py` · `src/codal_rag/indexing/metadata.py` · `src/codal_rag/retrieval/routing.py` · `src/codal_rag/retrieval/thesis.py` · `tests/unit/test_methods.py`

## Phase 5

Shared financial and verification modules retain v2 imports. Added controlled formulas, accounting dimensions and provisional bilingual taxonomy. 57 selected tests passed. Semantic validity and roles need expert review.

[d22ecf4](https://github.com/hhhesssammm/Codal_RAG_LLM/commit/d22ecf44897d22a3b70cc4d51b6df2cb0f89876e) · `docs/phase-log.md` · `src/codal_rag/egar/analyzer.py` · `src/codal_rag/egar/evidence.py` · `src/codal_rag/egar/financial.py` · `src/codal_rag/extraction/atomic.py` · `src/codal_rag/financial/__init__.py` · `src/codal_rag/financial/calculation.py` · `src/codal_rag/financial/taxonomy.py` · `src/codal_rag/verification/__init__.py` · `src/codal_rag/verification/evidence.py` · `src/codal_rag/verification/semantic.py` · `tests/unit/test_financial.py`

## Phase 6

E0 through E3 share the generator and final cap. Added gap categories, partial answers, replacement trace and failure isolation. 39 selected tests passed including synthetic saturation and timeout. No empirical effect measured.

[2edfc08](https://github.com/hhhesssammm/Codal_RAG_LLM/commit/2edfc08195d793c354f24972867fa8f1665a4785) · `docs/phase-log.md` · `src/codal_rag/egar/adaptive.py` · `src/codal_rag/extraction/context.py` · `src/codal_rag/pipelines/trial.py` · `tests/integration/test_adaptive_v3.py`

## Phase 7

Added resume and cancellation, registry CLI, separate diagnostics, blinded adjudication, aggregate denominators and macro comparisons. 14 focused tests passed including synthetic FAISS runs across all primary methods, hash mismatch and tamper rejection.

[6a9a713](https://github.com/hhhesssammm/Codal_RAG_LLM/commit/6a9a71388d70f54b596bdd245884ff038f321457) · `configs/thesis.json` · `docs/phase-log.md` · `src/codal_rag/cli.py` · `src/codal_rag/evaluation/judging.py` · `src/codal_rag/evaluation/oracle.py` · `src/codal_rag/evaluation/unified.py` · `src/codal_rag/experiments/commands.py` · `src/codal_rag/experiments/manager.py` · `src/codal_rag/experiments/report.py` · `tests/integration/test_thesis.py`

## Phase 8

Two integrated Streamlit views alongside five existing pages. 15 UI integration tests passed. Real browser PDF rendering and live services remain untested.

[22fbaa4](https://github.com/hhhesssammm/Codal_RAG_LLM/commit/22fbaa404567c662a6914cf484cf9ccb8fd2adbb) · `apps/codal_ui/pages/laboratory.py` · `apps/codal_ui/pages/studio.py` · `apps/codal_ui/state.py` · `apps/streamlit_app.py` · `docs/phase-log.md` · `tests/integration/test_studio_ui.py`

## Phase 9

Linux and Windows CI, fresh local lock, package builds, real converter on a synthetic PDF, documentation and known limits. 200 offline tests passed. 3 external tests excluded by default.

[2057de5](https://github.com/hhhesssammm/Codal_RAG_LLM/commit/2057de5ac0d8158faccd18badea3dae4020232e3) · `.github/workflows/research.yml` · `.gitignore` · `MANIFEST.in` · `pyproject.toml` · `requirements/research.lock`

[c45aada](https://github.com/hhhesssammm/Codal_RAG_LLM/commit/c45aada84f3ed2f543735823bc8c5e365dff993b) · `pyproject.toml` · `src/codal_rag/documents/ingestion.py` · `src/codal_rag/evaluation/unified.py` · `tests/conftest.py` · `tests/integration/test_external.py` · `tests/integration/test_pipeline.py` · `tests/unit/test_documents.py`

[2b58705](https://github.com/hhhesssammm/Codal_RAG_LLM/commit/2b587052621313de1a7803696b1e69800872939c) · `apps/codal_ui/pages/studio.py` · `src/codal_rag/benchmark/schema.py` · `src/codal_rag/benchmark/store.py` · `src/codal_rag/chunking/mapped.py` · `src/codal_rag/cli.py` · `src/codal_rag/evaluation/packets.py` · `src/codal_rag/experiments/commands.py` · `src/codal_rag/experiments/development.py` · `src/codal_rag/experiments/manager.py` · `src/codal_rag/experiments/registry.py` · `src/codal_rag/experiments/report.py` · `src/codal_rag/extraction/atomic.py` · `src/codal_rag/retrieval/thesis.py` · `tests/integration/test_thesis.py` · `tests/unit/test_protocol.py` · `tests/unit/test_studio.py`

Final documentation updates include README, the v3 guides and protocol pages, this log and the full optional lock.

## Protocol integrity audit at 167edb6

Clean research branch, identical upstream, master a06f82a. Baseline on Linux 3.12.16 with offline services and one OpenMP thread passed 214 checks, with three external checks deselected. Re-read the original Word XML. Its SHA-256, 553 insertions and 92 deletions match proposal-alignment.md. Paragraphs 382–405 and 488–499 control this revision. Retain the nine arms and paired company bootstrap. Exclude deleted text at 268, 405 and 487.

|Priority|Finding and effect|Planned boundary|
|---|---|---|
|Critical|manager accepts an authorization bit without a recorded development decision. Reusing the test for tuning cannot be detected.|Verify frozen protocol and provenance before services or index creation. Register one study run and append justified replacements.|
|Critical|Nominal alpha already returns −0.5 for AB/AB. Existing grouped counts are algebraically equivalent, but no assignment, missingness, duplicate ID or pre-resolution trail is enforced.|Explicit coincidences and independent shared-sample ratings. Keep adjudications separate.|
|High|Blind packets omit original coordinates. Paired judgments accept missing reasons and lack revision identity.|Bind assignments to source blocks and validate both orders.|
|Critical|Numerical questions require scalar question fields. Multi-claim scoring can silently omit a reference. Fixed 0.01 affects all units.|Version claim schema, anchor operands and require expert-approved policies before official use.|
|High|Failure with no predictions drops out of F1, contrary to paragraph 493. Incomplete runs cannot expose missing attempts.|Version evaluation, distinguish attempted failures, controls and absent observations.|
|High|Conversion target is informational, with no paired report, decision or converter binding.|Audit the identical 60 annotated pages and preserve reviewer provenance.|
|High|Legacy controller resolves scope. New adaptive path passes an optional empty scope and silently shares the generator.|Hold the allowed split and explicit restrictions across rounds. Record actual verification and search provenance.|

Decisions reserved for researchers include tie resolution, actual converter and exceptions, financial precision and tolerances, assignment coverage and evaluation basis. No numerical acceptance thresholds or mandatory second rating for all questions follow from the accepted text. No production corpus, approved annotations or model outputs were supplied.
