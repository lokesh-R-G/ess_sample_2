# Confirmed Defects

Findings are confirmed by current source. Runtime reproduction is pending because Python cannot launch.

## DEF-001 — COMPANY-scoped Accounts queue lacks resource context

- **Severity:** HIGH. **Module:** reimbursement RBAC. **File/function/lines:** `backend/app/reimbursement/routes/router.py`, `get_pending_accounts_claims`, 152-156; `backend/app/dependencies.py`, `require_permission`, 117-140; `backend/app/rbac/engine.py`, COMPANY 130-134.
- **Endpoint/collection:** `GET /api/v2/reimbursement/accounts/pending`; `reimbursement_claims`.
- **Existing / expected:** permission dependency receives no context; `require_permission` says only GLOBAL scopes succeed without context. COMPANY Accounts should see own-company claims across branches.
- **Root/reproduction:** missing trusted company context. Invoke as COMPANY-only Accounts user; expected authorization failure before queue service.
- **Evidence/impact:** service filters companyId, but permission runs first. Blocks Accounts workflow; fail-closed, no cross-company exposure shown; reimbursement delay.
- **Remediation/dependencies/tests:** provide authenticated authoritative company context; test same-company branches, cross-company 403, absent-company fail closed.

## DEF-002 — Payroll consumes calculated instead of approved amount

- **Severity:** HIGH. **Module:** payroll. **Files/functions/lines:** `backend/app/payroll/services/payroll_input_builder.py`, `build`, 280; `backend/app/payroll/services/payroll_processor.py`, `process_employee`, 303-310; approved value set in `reimbursement_service.py`, 153-164.
- **Endpoint/collections:** payroll processing `/api/v2/payroll/...`; `reimbursement_claims`, `payrolls`, `payroll_line_items`.
- **Existing / expected:** builder total and processor line item use calculatedAmount although Accounts writes approvedAmount. Payroll must consume final Accounts-approved amount.
- **Root/reproduction:** data-contract mismatch; seed eligible claim calculated=500, approved=350 and build input; current source yields 500.
- **Impact:** overrides Accounts decision; over/underpayment risk. No direct auth exposure.
- **Remediation/dependencies/tests:** agree canonical amount semantics and use consistently, including legacy null policy; test builder, processor, payslip and reports.

## DEF-003 — Approval updates and audit writes are non-atomic and unguarded

- **Severity:** HIGH. **Module:** approval/audit. **File/function/lines:** `reimbursement_service.py`, `process_hod_action` 102-137 and `process_accounts_action` 144-179; `router.py` 99-100.
- **Endpoint/collections:** Manager/Accounts action and modification routes; `reimbursement_claims`, `reimbursement_audit_logs`.
- **Existing / expected:** read/check then update by identifier only; no expected status predicate or modified-count check; audit separate. Exactly one transition and consistent audit expected.
- **Root/reproduction:** concurrently approve/reject same HOD_APPROVED claim or inject failure between writes.
- **Impact:** stale overwrites, contradictory history, payout risk. Security: authorized stale request can override later action. Financially material.
- **Remediation/dependencies/tests:** conditional CAS + transaction/durable event pattern; real replica-set tests, fault injection, one event/winner.

## DEF-004 — Payroll selection and settlement lack period/company/idempotency guards

- **Severity:** HIGH. **Module:** payroll settlement. **File/function/lines:** `payroll_input_builder.py`, reimbursement query 185-193; `payroll_processor.py`, persistence/writeback 280-334.
- **Endpoint/collections:** payroll processing; `reimbursement_claims`, `payrolls`, `payroll_line_items`.
- **Existing / expected:** query filters employee/status/deletedAt, not company or cycle/trip period; payroll/lines/status are separate writes; status update does not require still eligible. Correct period/company and single settlement expected.
- **Root/reproduction:** seed out-of-period/mismatched-company eligible record; run builder. Interleave two workers before status update.
- **Impact:** wrong period/company attribution and duplicate settlement; potential financial/security impact if company identity inconsistent.
- **Remediation/dependencies/tests:** define eligible-period policy; add company/period validation and idempotent atomic settlement coordinated with payroll persistence. Test retries, partial failure, concurrent workers, later cycle.

## DEF-005 — Accounts modification can reopen payroll-included claims

- **Severity:** HIGH. **Module:** Accounts modification/finalized protection. **File/function/lines:** `backend/app/reimbursement/routes/router.py`, `accounts_modify_reimbursement`, 65-100.
- **Endpoint/collections:** `PATCH /api/v2/reimbursement/claims/{claim_id}/accounts-modify`; claims, audit, payroll/payslips.
- **Existing / expected:** only existence and nonblank reason checked; any status is reset to PENDING_MANAGER_REVIEW, including PAYROLL_INCLUDED. Finalized history must not silently change; correction needs authorized workflow.
- **Root/reproduction:** no state/finalization guard; patch included claim as authorized Accounts user.
- **Impact:** claim/history diverges from payroll/payslip and can be resettled. Authorized role can mutate historical claim.
- **Remediation/dependencies/tests:** reject post-inclusion/finalized changes unless approved correction flow exists; test claim and payslip remain unchanged.

## DEF-006 — Arbitrary action strings produce rejection transitions

- **Severity:** MEDIUM. **Module:** action API. **File/function/lines:** `router.py`, ActionReq 138-140; service lines 120 and 153-155.
- **Endpoint/collections:** Manager and Accounts action POSTs; claims/audit.
- **Existing / expected:** action is unrestricted string; anything other than exact APPROVE is treated as reject. Only APPROVE/REJECT should be accepted.
- **Root/reproduction:** no enum validation/explicit branch. Send arbitrary action as authorized user; claim becomes rejected.
- **Impact:** accidental denial and misleading audit; no direct payroll eligibility bypass evidenced.
- **Remediation/dependencies/tests:** constrain schema and service; assert invalid action leaves claim/audit untouched.

## Suspected risks (not confirmed)

- Conflicting id/claimId may create ambiguous `$or` lookup; no conflicting dataset or index audit was run.
- Salary exposure through all payroll reports was not tested.
- Full V1/V2 regression behavior is unknown; no speculative regression is claimed.
