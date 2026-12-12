# Repository audit before implementation

Clean checkout at a06f82a, 13 commits in one history. master and feat/codal-intelligence-ui point there. feat/evidence-gap-adaptive-retrieval (8db5ab5) and fix/complete-rag-migration (76605cc) are ancestors. Branch for this work is feat/thesis-protocol-alignment. No original branches need rewriting.

Inventory of tracked sources, configs, tests and docs reviewed. The installable src/codal_rag package, CLI, apps/codal_ui, Persian normalization, Markdown parser, both chunkers, exact FAISS, BM25/RRF, extraction, v1 proxy evaluations and optional v2 controller already exist. Keep these paths for compatibility. No real annual-report corpus, completed gold set or model artifacts in the checkout. examples and fixtures are unsuitable for scientific scores. No CI workflow. requirements/windows-validated.txt is an install recipe. Baseline on Linux CPython 3.12.16 with editable dev/ui dependencies and OMP_NUM_THREADS=1 passed 177 tests with 2 external tests deselected. Ruff passed.

|Phase|Observed gap and evidence at baseline|Implementation and acceptance gate|
|---|---|---|
|1|evaluation/benchmark.py requires scope to match gold company. pipelines/research.py gives it to both search and extraction. BM25 corpus statistics span the index.|Use split allowlists, independent optional user scope and public projection. Test decoy reports and isolation.|
|1|research_metrics.py counts correct even when semantic_support is false and conflates level. matches uses substring. egar/evidence.py defaults to UTF-8 bytes.|Independent judgments, one-to-one grounded TP, coordinate union and generation tokenizer.|
|2|source_units.py reconstructs approximate whitespace matches after splitting. Markdown input only.|Build immutable source coordinates before splitting, preserve source files and conversion failures. Audit actual pages before selecting converter.|
|3|Schema 2 has one question level, one global evidence list, no review history. No annotation UI.|Versioned per-claim alternatives, split validation, SQLite revision history and frozen manifests.|
|4|ARMS and CLI hard-code A/B/C/D/D+EGAR. structure.py reserves path tokens during splitting.|Registry, same source chunks reused for ablation, independently prepared representations, bounded reranker and fallback routing.|
|5|Calculations and judge coupled to egar. No controlled label catalog.|Extract validation and extend Decimal operations.|
|6|controller.py prioritizes already used chunks, then additions. Failed calls end in abstention.|Independent E arms, adaptive eviction trace, distinct statuses and budgets.|
|7|research.py saves to mutable directories. Existing paired bootstrap supports company clusters. No oracle separation.|Checkpoints, fingerprint validation, diagnostics, missing denominators and comparisons.|
|8|Five Streamlit views expose legacy workflows.|Integrate corpus, annotation, experiment and evidence views in existing app.|
|9|Offline and opt-in external tests exist but no locked CI matrix.|Regression, synthetic integration, packaging and cross-platform CI. Record untested paths.|
