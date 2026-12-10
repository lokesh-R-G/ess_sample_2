# Migration, Rollout and Rollback Proposal

No migration or database index was executed or created. Source database `essl_production` remains strictly read-only. No automatic approved-amount backfill, identifier regeneration, duplicate deletion, audit deletion, or finalized payroll rewrite has been performed.

Before any future migration proposal is executable:

1. Run read-only duplicate/conflict inventory in an isolated snapshot or explicitly authorized read-only source session.
2. Reconcile canonical/legacy claim identifiers and active payroll inclusions; require owner review for conflicts.
3. Rehearse additive migration and rollback only in a disposable database with the exact schema/index set.
4. Record before/after claim counts, amounts, active inclusion counts, payroll totals and audit references.
5. Propose partial unique active-inclusion index on canonical claim identity only after conflict resolution and test it in the disposable DB.
6. Obtain separate authorization before any source DB migration/index creation.

Rollback should disable new writes first, preserve audit history and prior payroll snapshots, and avoid rewriting finalized payslips. This is a proposal only; migration/release remains DEFERRED.
