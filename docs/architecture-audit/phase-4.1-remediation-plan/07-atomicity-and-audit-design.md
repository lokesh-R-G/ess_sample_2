# Atomicity, Concurrency and Audit Design

**Related finding:** DEF-003. **Prerequisite:** usable replica-set MongoDB or documented alternate consistency design.

## Approval mutation

Use one service-owned transition operation. Resolve the claim by canonical business identifier, validate action/actor/scope, prepare event, then in one Mongo session transaction:

1. `update_one` by immutable `_id` (or verified unique claimId), expected current status, and expected version if versioning is added; set next status, amount metadata, actor/time.
2. Require `matched_count == 1` and `modified_count == 1`; otherwise abort and return stale conflict (HTTP 409).
3. Insert immutable `reimbursement_audit_logs` event with eventId/correlation ID, employeeId/companyId, actor ID/role, prior/new status, financial before/after snapshot, mandatory reason where relevant, timestamp and request ID.
4. Commit. Transaction retries must be idempotent and must not create multiple audit records; stable event id or transaction retry semantics needed.

Accounts modification uses the same transaction and current status guard. Its audit must be written with the proposal fields and original snapshots. If transactions unavailable, do not silently replace with two writes; require an approved durable outbox/reconciliation design with explicit intermediate recovery semantics.

## Mongo transaction prerequisites

Mongo multi-document transactions require a replica set or sharded cluster and compatible server/driver. Test against isolated replica-set Mongo with same MongoDB version/topology as target environment; never use the configured `essl_production` backup. Existing app uses Motor/PyMongo session patterns in employee and leave-ledger services, demonstrating code conventions, but their success does not prove deployed topology.

## Payroll transaction boundary

The minimum all-or-nothing boundary spans active payroll version/doc, line items, and each reimbursement claim reservation/assignment. Use conditional claim updates so only `PAYROLL_ELIGIBLE` claims with no other-cycle assignment can be consumed; bind to `cycleId`, `payrollId` and approved amount snapshot. A transaction should also guard the payroll run status. For draft recalculation, replace the active draft version within a transaction and leave finalized versions/line items immutable. If payroll documents are too large for one transaction, process deterministic per-employee work items with durable idempotency keys and recovery state; this alternative needs architecture review.

## Audit guarantees

Application-level append-only: no update/delete service method for prior events; event corrections append superseding events. Database-level immutability depends on Mongo user privileges/backup governance and must be reviewed separately. Avoid storing unnecessary salary data in reimbursement audit. Include only claim financial values.

## Required fault tests

Force claim update failure, audit insert failure, transient transaction retry, process interruption before commit, duplicate request, and concurrent approve/reject/modify. Assert no split-brain state/audit and one winner. For payroll, fault after payroll insert/line insert/claim consume and ensure transaction rollback or deterministic retry does not duplicate lines or payouts. Real Mongo only for transaction/concurrency claims; mock tests cover deterministic validation only.
