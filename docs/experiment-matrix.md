# Registered experiments

Use `codal-rag thesis` with a CodalBench v4 snapshot and [study freeze](codalbench-guide.md) for proposal Test. Its default is the nine methods below. All read the same accepted Markdown revision in a split. The registry and typed defaults live in [registry.py](../src/codal_rag/experiments/registry.py) and [thesis.json](../configs/thesis.json). Method manifests include component flags, version, settings, model profiles and limits. Defaults are candidates for development.

|ID|Boundaries|Representation|Search and adaptation|
|---|---|---|---|
|B1|Fixed|Body|Dense|
|B2|Fixed|Body|Dense + independent BM25 fused by RRF|
|B3|Fixed|Body|B2 then at most 30 pairs for a cross encoder. Cheng component adaptation|
|B4|Fixed|Body|Public document matching then B3. HDRR component adaptation|
|B5|Fixed|Generated tags at index time|B2 with cached topics, entities, questions and implicit relations. Dadopoulos component adaptation|
|B6|Fixed|Structural|B2 with company, year, period and section path. Yousuf component adaptation|
|P1|Structure|Structural|Dense|
|P2|Structure|Structural|Hybrid as B2|
|A1|Same as P2|Structural without path|Hybrid as P2|

All arms have runnable code and synthetic integration checks. B3–B6 adapt specific components. Full reproductions and real model results are outside this evidence. A1 reuses P2's boundary array. The path is omitted from sparse, dense and generator inputs. Source inspection can recover it from the frozen block. Metadata has a common reserve before splitting, so unaugmented methods receive the same body windows. Heading blocks supply context. Gold passages should select the supporting body or cells. Oversized structural paragraphs split on token boundaries. Tables split at rows with repeated headers. An oversized header or row stops preparation for review. Page-separated fragments remain distinct unless a reviewer reconciles them before freezing.

|Right minus left|Interpretation|
|---|---|
|B2 − B1|Hybrid on fixed windows|
|B3 − B2|Reranking including its candidate cap|
|B4 − B3|Routing|
|B5 − B2|Generated index metadata|
|B6 − B2|Structural context|
|P2 − P1|Hybrid on structural chunks|
|P2 − B2|Primary combined change|
|P2 − B6|Boundary change under common structural rules|
|P2 − A1|Heading path|
|P2 − B3, B4, B5, B6|System comparisons. The B6 pair appears once in the report|

The initial [E5](https://huggingface.co/intfloat/multilingual-e5-base) profile uses query and passage prefixes, a 512-token model ceiling and normalized vectors. [BGE-M3](https://huggingface.co/BAAI/bge-m3) uses its dense vector only, no E5 prefixes and an 8192 ceiling. The actual encoder applies its own length check. The independent BM25 implementation uses k1 1.5 and b 0.75. The RRF constant defaults to 60. [Jina](https://huggingface.co/jinaai/jina-reranker-v2-base-multilingual) is a configurable candidate. Custom remote code is disabled by default. Review model code, licensing and immutable revision separately before enabling it in a trusted local configuration.

Historical `experiment` and `research-evaluate` preserve A, B, C, D and D+EGAR with the legacy schema. Their representations, token accounting and mappings differ. Never relabel old outputs as new arms. Refer to [EGAR evaluation](egar-evaluation.md) for the common exploratory scope policy across E0–E3. Neighbor expansion and parent-child retrieval have no default path into P2. Register any new intervention under a distinct method version.
