# Reimbursement State Machine and Financial Contract

## Implemented source paths

- `backend/app/reimbursement/services/reimbursement_service.py`: service-level action allowlist, expected-status/revision compare-and-set, revision-bound Manager and Accounts approvals, mandatory Accounts modification reason, preserved original inputs/calculation, policy-backed trip input recalculation, explicit override proposal, invalidation of prior approval, and return to `PENDING_MANAGER_REVIEW`.
- `backend/app/reimbursement/routes/router.py`: request schema restricts actions to `APPROVE`/`REJECT`, forbids extra action fields, and carries expected revision.
- `backend/app/reimbursement/schemas/__init__.py`: response fields include canonical `claimId`, nullable approved amount, revision.

## Operational transitions (no new status)

`SUBMITTED → HOD_APPROVED → PAYROLL_ELIGIBLE → PAYROLL_INCLUDED`; Accounts rejection terminates eligibility. Accounts financial modification from an eligible mutable claim returns it to `PENDING_MANAGER_REVIEW`; Manager reapproval returns it to `HOD_APPROVED`, where Accounts must act again. Detail reads do not mutate. No mandatory `ACCOUNTS_REVIEW` status is introduced.

The service does not accept a zero Accounts final approval while D-16 is pending. D-17 decimal/two-place rounding is not finalized; the current payroll model boundary still uses float. D-18 payment confirmation is not implemented, and payroll inclusion is not described as payment. D-15 historical Manager/reassignment is unresolved; current Manager lookup is used.

**Status: IMPLEMENTATION IN PROGRESS.** The service tests use mongomock and an explicitly non-transactional unit adapter; they are business-rule tests only and have not completed in this session. No transaction guarantee is claimed.
