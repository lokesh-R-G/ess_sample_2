# Finalized Payroll Protection Plan

**Related finding:** DEF-005. **Business decision:** D-06/D-07.

## Current lifecycle observed

`PayrollRunService` transitions company payroll run through `ATTENDANCE_FINALIZED -> PROCESSING -> CALCULATED -> ADMIN_REVIEW -> FINALIZED -> PUBLISHED -> EXPORTED/CLOSED`. `PayslipService.publish_payslips` permits publication only when run is FINALIZED/PUBLISHED. `PayrollProcessor.process_employee` supports explicit recalculation and versions payrolls, but the reviewed function does not itself check company payroll-run final status before invalidating an active version. Accounts modification route resets any claim status to PENDING_MANAGER_REVIEW without checking `PAYROLL_INCLUDED`, payrollCycleId, run status or published payslip.

## Proposed protections

- At reimbursement modification and rejection service boundaries, reject if claim is assigned to a payroll cycle whose company run is FINALIZED/PUBLISHED/EXPORTED/CLOSED or if its payroll record/payslip has reached the approved immutable point. Use authoritative claim/payroll linkage, not a UI lock.
- At payroll recalculation entry, verify run state and route permission. Draft/admin-review recalculation may create a new version only under the existing authorized path; finalized/published historical rows and payslips remain immutable.
- Ensure the decision about when money is considered “settled” is explicit: current app has payroll `Generated`/`Paid` and run `FINALIZED`/`PUBLISHED`, but the exact bank payment confirmation pathway is not established in reviewed reimbursement code.
- If a post-final correction is approved, use an existing payroll adjustment/correction mechanism only after confirming it supports reimbursement claim linkage and approval/audit. Otherwise raise a new separately approved design; do not rewrite old payslips or invent a policy in Phase 4.1.

## Tests

Include claim in draft payroll, recalc draft, finalize run, publish payslip, then attempt Accounts modification/rejection and payroll recalculation. Assert either allowed draft versioning or 409 for immutable final records per decision; previous payroll snapshot, line item and payslip bytes/data remain unchanged. Verify correction, if approved, is additive, linked to original claim/payroll and visible in reports.
