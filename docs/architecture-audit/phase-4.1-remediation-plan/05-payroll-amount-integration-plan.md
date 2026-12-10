# Approved Amount Payroll Integration Plan

**Related finding:** DEF-002. Depends on `04-financial-data-contract.md` and decision D-04/D-07.

## Flow and modifications

1. Accounts final approval persists `approvedAmount` only after valid `HOD_APPROVED` (or Manager reapproval flow) and emits final audit event.
2. `PayrollInputBuilder.build` selects only claims eligible for the target company, employee, cycle/period and not reserved/settled elsewhere; it validates `approvedAmount` exists and is finite/nonnegative. It must not use a silent calculatedAmount fallback. Legacy invalid eligible claims are reported/quarantined according to approved decision.
3. `PayrollCalculationInput.reimbursementRecords` carries stable claimId, amount, relevant date and existing `_id` for compatibility. `reimbursementsTotal` sums the canonical amount once; existing pay calculation remains untouched.
4. `PayrollProcessor` uses the same snapshot amount for `reimbursementAmount`, `payloadSnapshot.reimbursementsTotal`, reimbursement line items, claim reservation metadata, payslip builder inputs and reports. Remove all independent selection/fallback logic in downstream surfaces.
5. Payslip data builder already uses persisted payroll reimbursement amount/snapshot; verify payslip PDF and UI use the same total, without adding it twice to gross/net. Payroll export and Payroll Control display should use final approved/processed amount; UI may show requested/calculated/approved separately for review.

## Files to inventory/change

- **MODIFY:** `backend/app/payroll/services/payroll_input_builder.py` (selector, validation, approved amount sum).
- **MODIFY:** `backend/app/payroll/services/payroll_processor.py` (line items and snapshots, settlement transaction/idempotency package dependency).
- **MODIFY as verified:** `backend/app/payroll/services/payslip_data_builder.py`, payroll export/report routes only if they use a separate amount or duplicate; initial read shows payslip currently uses persisted reimbursement aggregate.
- **MODIFY:** `backend/app/payroll/routes/admin_payroll_routes.py` reimbursement read model currently returns claims/status; add explicit financial fields and scoped filters without salary payload.
- **MODIFY:** `src/pages/admin/payroll/tabs/ReimbursementDeductionTab.tsx`, `src/pages/admin/AdminPayrollControl.tsx` (or actual resolved file), `src/pages/employee/Payslip.tsx` to label requested/calculated/approved/included values correctly.
- **REUSE:** existing PayrollCalculationInput and line-item entities; do not change PF, ESI, CTC or rounding.

## Invariants

- Employee+cycle payroll reimbursement equals the sum of unique selected `approvedAmount` values.
- Every reimbursement line item amount equals the claim's final approved amount captured in that payroll version.
- Sum of reimbursement line items equals `payroll.reimbursementAmount` and `payloadSnapshot.reimbursementsTotal`; payslip and export show the same value once.
- Missing/invalid amount blocks that claim and reports an actionable error; never silently substitute the calculated amount.
- Recalculation of an unfinalized draft may replace the active payroll version but does not create a second settlement or mutate finalized history.

## Compatibility

Do not change public salary/payroll output shape unless needed; additive explicit reimbursement line metadata preferred. Preserve historical snapshots and line items. Existing `PAYROLL_INCLUDED` and payrollCycleId records must be reconciled before new filtering. Any missing amount historical records use approved legacy decision, not a code fallback.
