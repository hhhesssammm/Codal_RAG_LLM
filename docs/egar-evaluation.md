# Independent EGAR study

Evidence-Gap-Guided Adaptive Retrieval is a project extension. Its contribution is a hypothesis.

|Method|Initial search|Verifier|Supplement|Final packing|
|---|---|---|---|---|
|E0|P2|Off|Off|Ordinary|
|E1|P2|On|Off|Ordinary|
|E2|P2|On|Targeted|Stable ordering by round-local rank|
|E3|P2|On|Targeted|Source diversity, anchor and new-evidence priorities|

Run the four together under one settings file. Compare E1 − E0 for verification, E2 − E1 for additional searches with reassessment, and E3 − E2 for packing. Both E1 and E2 share the verifier, generator, input, evidence and chunk caps. Compare their actual call counts and time. The ordinary E2 rank merge breaks ties in arrival order. E3 recomputes priorities after each selection and logs excluded candidates and duplicate reasons. These heuristic weights are versioned in [adaptive.py](../src/codal_rag/egar/adaptive.py).

Inspect initial Recall@5 separately from final context coverage, claim-level grounded F1, partial responses, unsupported claims, control abstention, new evidence use and budget failures. Count each query and separate index preparation from answering. Inspect private gold only after traces are complete. Keep the evaluator independent of the verifier. Report shared model identity and residual self-preference risk if resources require reuse.

Each generation and verification attempt has input/output usage when available. Budget limits apply per trial. Initial indexing and B5 tag generation are separate. Missing usage leaves cost unknown. A timeout ends the trial and is a system failure. A remote request already sent may still consume tokens. Review traces for unnecessary searches, repeated facts, cross-period drift and conflicting claims. Supplements stay within the allowed corpus and explicit user filters. A judge's sufficiency label is never an evaluation gold label.

## Scope and verifier in protocol 4.0

All E arms use the same experimental scope rule. Supply `--user-scopes` only for E runs, as a JSON map keyed by public question ID. Each value may contain lists of `companies`, `symbols`, `years`, `periods` or `document_ids` explicitly supplied by the user. Do not construct that file from private benchmark fields. No scope file is needed to analyze the question.

Resolve against metadata from the authorized split. Intersect user filters with public identity and period clues. Explicit comparisons can cover multiple reports. A single compatible report is usable. Unresolved identity, ambiguous periods and conflicts stop with `ambiguous_scope` and a reason. Keep the resolved document IDs fixed even when a follow-up contains no entity. Reject conflicting supplementary queries, repeated queries and duplicate evidence. Check candidate identity, source intervals, retrieval configuration and index consistency. Inspect accepted and rejected queries, novel evidence, dropped candidates, budgets and stopping reasons. Unrecognized aliases remain a development risk.

E0 uses P2 components under that common E-series scope rule. Do not pool its outputs with primary P2. The primary methods retain their original split-wide corpus and B4 routing fallback. Run the E series in a separate directory. Proposal Test still needs the registered study freeze. Oracle is a separate diagnostic and alone receives reference evidence.

An empty verifier setting reuses the generator. The same model ID is marked `shared` even when configured explicitly. A different ID requires a revision and is recorded as `separate_model`. The effective model, revision, verification prompt hash and decisions accompany usage, calls and estimated costs when known. Distinct names do not prove statistical independence or distinct hosted weights. Neither configuration constitutes human validation. No real E-series effect was measured.
