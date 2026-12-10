# Settlement Idempotency Design

**Related finding:** DEF-004. Depends on approved financial contract and period policy.

## Definitions to approve

Distinguish **calculation** (draft payroll snapshot), **assignment/reservation** (claim attached to one payroll cycle), **finalization** (payroll values become immutable in this application), and **actual payment/settlement** (bank/payment evidence, if represented). Current `PAYROLL_INCLUDED` and `payrollStatus=INCLUDED` indicate inclusion, not proof cash was paid. Do not call inclusion “settled” until D-07 is resolved.

## Preferred minimal design

Keep a single source claim in `reimbursement_claims`, with canonical claimId and assignment fields such as payrollCycleId/payrollId and captured approved amount. Within an idempotent transaction, use conditional update requiring status `PAYROLL_ELIGIBLE` and unassigned claim; create payroll record and line item referencing claimId. For same-cycle draft recalculation, the same claim may appear in replacement payroll version but must be one active inclusion; preserve prior inactive draft version as audit snapshot per existing payroll versioning policy. For a different cycle, already assigned/finalized claim must be excluded. Add an idempotency key derived from stable claimId + cycleId + active payroll version/request only if current schema cannot uniquely enforce that invariant.

No new settlement collection by default. If real bank settlement needs distinct lifecycle and uniqueness beyond embedded claim state, present a separate ledger proposal; do not create a duplicate reimbursement workflow.

## Uniqueness and recovery

Potential constraints: unique canonical claimId among claim docs after collision inventory; unique active payroll line mapping for `(claimId, payrollCycleId, active payroll version)` if line item schema supports an explicit claimId field; one final assignment per claim. Existing componentId `reimb_<Mongo _id>` is not a business identity contract. Unique-index creation must be preceded by read-only duplicate reports, cleanup plan and rollback; don't drop historical rows.

Crash/retry protocol: transaction commit means all payroll/line/claim changes visible; transient failure retries with same idempotency key; response loss followed by retry resolves to existing active inclusion. Draft recalculation may create a new version intentionally, but only one active payroll version and one final settlement remain. After finalized/published, no recalculation path may rewrite it; corrections follow approved separate adjustment policy.

## Required tests

Double calculation; retry after each injected write failure; draft recalculation; process restart; two workers for same claim/cycle; same claim against next cycle; two payroll runs overlapping; claim becomes modified while payroll worker is reserving it; finalized claim rejection/modification; verify immutable prior payslip and single reimbursement line per active/final payroll. Use real replica-set Mongo for all concurrency and transaction scenarios.
