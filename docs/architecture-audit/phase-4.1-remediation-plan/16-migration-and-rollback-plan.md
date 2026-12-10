# Migration and Rollback Plan

No migration is authorized by this plan. All data inspection is read-only until explicit approval.

## Phase 0 — preflight and inventory

1. Confirm test database target is isolated and never `essl_production`; use synthetic or approved scrubbed snapshot. The existing ESS/HRMS integration runner creates `essl_itest_<run_id>` but inspect its client initialization and source before use; fail closed unless target database name is clearly test-only.
2. Capture existing `reimbursement_claims`, `reimbursement_audit_logs`, payroll line items, payrolls, cycles/runs and payslip counts/field-shape summaries without exporting personal data.
3. Report missing/invalid approvedAmount by status/company/period; duplicate/conflicting `id`/`claimId`; claims already included/assigned; orphan payroll lines; contradictory claim/payroll amounts; status vocabulary counts; existing indexes.
4. Do not include names, salaries, tokens or connection strings in artifacts.

## Expand-and-verify rollout

- Deploy backward-compatible readers that resolve canonical claimId and fail closed on ambiguous identity. Continue serving old `id` response alias.
- Begin writing canonical claimId and explicit approved amount metadata for new approvals only. Do not change historical records.
- Deploy strict amount consumer only after legacy no-approved claims have an approved handling policy; missing values must be surfaced/quarantined, never fallback silently.
- Add audit/transaction logic behind a feature-safe deployment only after transaction support verified in isolated replica set and target topology is confirmed by owner.
- Add indexes only after duplicate group report; use a controlled script with dry-run, per-batch checkpoints, duplicate precheck, create-index failure stop, and post-index assertions. Do not drop unrelated indexes.

## Historical options

- Leave old eligible claims untouched and exclude/hold them for manual review (safest data integrity, payment delay).
- Individually reconcile against immutable approval event and payroll snapshots with Finance authorization; append correction event and preserve original values.
- Backfill only if source evidence establishes exact approved amount; record operator, evidence, before/after and date. No global calculatedAmount copy.

## Rollback

- Application rollback retains stored additive fields/events; old code may ignore unknown fields. Keep canonical `claimId` and original fields; never delete historical audit records.
- If transaction implementation fails, disable new mutation path or roll back application only if no committed data relies on new semantics; retain append-only events for manual reconciliation.
- If a unique index cannot build, abort; do not auto-delete/rename colliding claims. Keep dual-read until data owner resolves conflicts.
- If payroll consumer deployment reveals amount mismatch, stop new cycle processing and reconcile draft runs before finalization. Never rewrite finalized payroll/payslips. Any already-finalized incorrect amount requires separate approved correction workflow.
- Rollback approval owner: Finance/payroll owner for financial data, HR/security owner for role scope, application owner for deployment.
