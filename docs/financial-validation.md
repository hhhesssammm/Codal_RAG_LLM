# Financial validation policy

The shared engine is [financial/calculation.py](../src/codal_rag/financial/calculation.py). Historical imports resolve through egar/financial.py. No execution of generated expressions or arbitrary Python is permitted. The allowlist uses Decimal arithmetic. The historical 0.01 absolute check remains for legacy calls only.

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

For generated computed claims provide `calculation` with operation, operands, result and result_unit. Each operand records evidence_id, exact quote, zero-based offset within that passage, value, unit, period, role for named ratios, scope (consolidated or separate), basis (forecast or actual) and presentation (restated or original). Trace records sign and scale. The result must appear in claim_text. Keep calculation and source identifiers together in exports.

The implementation treats one toman as ten rials and supports هزار، میلیون، میلیارد. Check denominations against the original before acceptance. Persian/Arabic digits, decimal separators, parenthesized negatives and signs are normalized. Mixed reporting bases, ambiguous units without anchored headers, missing evidence, unsupported operations, reversed four-digit annual periods and incompatible periods fail validation. Arithmetic on percentage operands is excluded until a percentage-point policy is registered. Claims with deterministic errors cannot count as grounded.

Correct arithmetic alone cannot demonstrate that the row is economically appropriate, that the stated consolidation/performance basis reflects the document or that two dates are comparable. These require review. Named ratios and cross-period conventions are proposed implementation policies awaiting financial expert validation.

## Claim-level policy in schema 4

Each numeric gold claim specifies its result, result unit, financial period, operation, ordered operands and `financial_policy`. Gold operand IDs must coexist in one sufficient evidence set. Offset zero is the first Unicode character of the cited canonical span. Generated operand offsets are relative to the cited passage. Verify each quote independently in its own coordinate system. Never expose the gold policy, answers or roles to retrieval or generation. A structural calculation check during generation can remain `pending_result_policy` until private scoring.

The policy contract `financial/1` takes `precision` in decimal places, `rounding_mode` from Python Decimal, `result_unit`, nonnegative decimal strings `absolute_tolerance` and optionally `relative_tolerance` as a fraction. Let r be the computed result rounded once with the specified precision and rule. Accept a reported number x only in the registered denomination and when |x − r| ≤ max(absolute_tolerance, |r| × relative_tolerance). Omit the relative term when unset. Apply the check to the gold arithmetic and again to generated arithmetic and the reference comparison. Operation, operand roles, values, units, periods, scope, basis and presentation must agree. Citation sufficiency remains a separate condition.

A pilot may declare `status=provisional`. Official proposal data require `status=approved` and `approved_by` for each applicable policy. Preserve the actual expert decision externally and version changes through a new snapshot. Test fixture numbers and rounding modes are software examples only. No scientific tolerance, percentage-point convention or approval has been established.
