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
