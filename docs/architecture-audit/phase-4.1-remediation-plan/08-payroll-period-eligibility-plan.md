# Payroll Period and Eligibility Plan

**Related finding:** DEF-004. **Business decision required:** D-01 and D-02.

## Current behavior

`PayrollInputBuilder` selects claims for an employee by `status=PAYROLL_ELIGIBLE` and `deletedAt=None`; no company, claim date, cycle range or approvedAt cutoff predicate appears in that reimbursement query. Trip date exists under `tripSheet.tripDate`. Cycle start/end are available to builder; payroll run is company-specific. Accounts approval time is currently `updatedAt`, not a canonical approvedAt field.

## Proposed technical control

Once the period rule is approved, calculate eligible cycle from an explicit reimbursement business date and approval/cutoff policy. Do not infer from current employee company or server date. Validate:

- claim employeeId is in payroll employee set for that cycle;
- claim company assignment matches authoritative company policy for the reimbursement event (current vs at expense date requires decision);
- claim event date is within allowed period/cutoff rule;
- final Accounts approval timestamp is before/after cutoff as specified;
- approvedAmount is valid and claim is not assigned/settled elsewhere;
- cycle status permits draft calculation.

Persist a stable cycle assignment on claim/payroll snapshot and audit linkage. Keep the trip date and approval timestamp as separate values. Use indexed normalized date fields only after legacy format inventory; today tripDate is string YYYY-MM-DD in TripSheet model.

## Options needing decision

Late approvals may go to original expense month, next open cycle, or remain pending until manual assignment. Payroll cutoff may assign claims approved before cutoff only, or allow late claims in next cycle. Company transfer can assign liability to company at trip date, approval date, or payroll date. D-01/D-02/D-03 recommend expense-date ownership and next open cycle for late approval, but require Finance approval.

## Index candidates

Evaluate `{employeeId,status,tripSheet.tripDate}`, `{companyId,status,tripSheet.tripDate}`, and assignment fields with actual query plans and cardinality. Avoid adding a wide index speculatively. Use `deletedAt` semantics consistently. Index creation only follows read-only duplicate/index inventory, isolated benchmark and approved rollout.
