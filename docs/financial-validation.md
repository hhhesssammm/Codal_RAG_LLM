# Financial validation policy

The shared engine is [financial/calculation.py](../src/codal_rag/financial/calculation.py). Historical imports resolve through egar/financial.py. No execution of generated expressions or arbitrary Python is permitted. The allowlist evaluates Decimal operations with absolute result tolerance 0.01 in the requested output unit.

|Operation|Operand order and output|
|---|---|
|identity, sum, difference|One reading or two amounts. Convert to base rials before reporting in the selected denomination|
|ratio, percentage|a / b or 100 × a / b|
|percentage_change, percent_change|Current then base, 100 × (current − base) / base. Reject zero and negative bases for expert review|
|gross_profit_margin|gross_profit then revenue, percent|
|operating_profit_margin|operating_profit then revenue, percent|
|current_ratio|current_assets then current_liabilities, dimensionless|
|working_capital|current_assets minus current_liabilities|
|revenue_share|segment_revenue then revenue, percent|

For v3 computed claims provide `calculation` with operation, operands, result and result_unit. Each operand records evidence_id, exact quote, zero-based offset within that passage, value, unit, period, role for named ratios, scope (consolidated or separate), basis (forecast or actual) and presentation (restated or original). Trace records sign and scale. The result must appear in claim_text. Keep calculation and source identifiers together in exports.

The implementation treats one toman as ten rials and supports هزار، میلیون، میلیارد. Check denominations against the original before acceptance. Persian/Arabic digits, decimal separators, parenthesized negatives and signs are normalized. Mixed reporting bases, ambiguous units without anchored headers, missing evidence, unsupported operations, reversed four-digit annual periods and incompatible periods fail validation. Arithmetic on percentage operands is excluded until a percentage-point policy is registered. Claims with deterministic errors cannot count as grounded.

Correct arithmetic alone cannot demonstrate that the row is economically appropriate, that the stated consolidation/performance basis reflects the document or that two dates are comparable. These require review. The strict v3 contract is stronger than the compatibility checks used by legacy v2 judgments. Named ratios and cross-period conventions are proposed implementation policies awaiting financial expert validation.
