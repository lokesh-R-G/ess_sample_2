# Route, RBAC and Identifier Implementation

## Changes

- `backend/app/reimbursement/routes/router.py`: replaced token-parsing fallback helper that logged bearer tokens and embedded a fallback secret; routes now derive SELF from the authenticated employee, TEAM from the authenticated Manager, and COMPANY from authenticated Accounts assignments. Collection paths and claim paths use separate trusted contexts. Existing `reimbursement.approve` and `reimbursement.manage` permissions are used; no new permission was added.
- `backend/app/rbac/engine.py`: TEAM scope consumes server-built `managerId` context, never a caller-supplied scope. Manager team claims are constrained by current reporting records and company.
- `backend/app/reimbursement/repositories/claim_identity.py`: new resolver queries canonical `claimId` and legacy `id`, returns only one matching record, 404 when absent, conflict when multiple matches exist. `_id` remains internal.
- `backend/app/reimbursement/services/reimbursement_service.py`: collection service filters claims for the current team or company; employees use their authenticated permanent employee identity.

## Status and gaps

Implementation is present but API execution has not completed. No seven-role permission matrix or two-company/two-branch dataset was executed. Employment-history duplicate/current-record ambiguity and terminated SELF read-only behavior still need direct tests. Accounts individual-salary non-disclosure is not yet evidenced. Identifier collision inventory is NOT RUN; no indexes were created.
