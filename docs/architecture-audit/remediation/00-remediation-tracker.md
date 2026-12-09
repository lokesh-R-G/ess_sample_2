# 00 — Remediation Tracking Document

**Project:** ESS/HRMS Architecture & Security Remediation  
**Repository:** `C:\ess\ess_sample_2`  
**Started:** 2026-12-09  

---

## Baseline Test & Build Results (Phase 0)

| Check | Command | Status | Notes |
|---|---|---|---|
| Backend `pytest` (baseline) | `python -m pytest backend/app/tests/ -q --tb=no` | `75 passed, 3 failed` | Pre-existing failures: `test_concurrent_employee_creation`, `test_doj_resolution_legacy_and_employment_history`, `test_http_endpoints_revoke_and_decide` |
| Backend `pytest` (post-Phase 1) | `python -m pytest backend/app/tests/ -q --tb=no` | `76 passed, 3 failed` | 0 new regressions |
| Phase 1 Security & RBAC | `python -m pytest backend/app/tests/test_phase1_security_rbac.py -v` | `3 passed` | Exit code 0 |
| Backend `pytest` (post-Phase 2) | `python -m pytest backend/app/tests/ -q --tb=no` | `80 passed, 3 failed` | 0 new regressions (same 3 pre-existing failures) |
| Phase 2 Data Integrity | `python -m pytest backend/app/tests/test_phase2_data_integrity.py -v` | `2 passed` | Exit code 0 |
| Frontend TypeScript | `npx tsc --noEmit` | `PASSED` | Exit code 0 |

---

## Issue Tracking Matrix

| Issue ID | Phase | Root Cause | Affected Files & Functions | Affected API Endpoints | DB Impact | V1/V2 Deps | Proposed Fix | Regression Risks | Required Tests | Status |
|---|---|---|---|---|---|---|---|---|---|---|
| `SEC-001` | P1 | `get_current_user` & raw `db.users` queries don't exclude `passwordHash` | `backend/app/dependencies.py:get_current_user`, `backend/app/api/routes/admin.py`, `backend/app/api/routes/profile.py` | `GET /api/v1/admin/users/`, `GET/PUT /api/v1/profile/me/`, `PUT /api/v1/profile/{emp_id}/` | None (projection only) | V1 | Add `{"_id": 0, "passwordHash": 0}` projection & strip `passwordHash` in `get_current_user` | Auth login still needs `passwordHash` in `auth_service.py` | Assert `passwordHash` absent in all user/profile responses | `PENDING` |
| `SEC-002` | P1 | `PUT /api/v1/profile/{emp_id}/` accepts `payload: dict` | `backend/app/api/routes/profile.py` | `PUT /api/v1/profile/{emp_id}/` | None | V1 | Replace `payload: dict` with strict `ProfileUpdateRequest` schema + `require_permission` | Frontend profile edit must still work for allowed fields | Reject `role`/`passwordHash` in payload | `PENDING` |
| `SEC-003` | P1 | `src/lib/api.ts` throws `ApiError` on 401 without clearing auth storage | `src/lib/api.ts:request` | All frontend API calls | None | V1+V2 | Clear `localStorage` & redirect to `/login` on 401 (except `/auth/login`) | Avoid redirect loop on login page | Unit/build check | `PENDING` |
| `RBAC-001` | P1 | Unauthenticated debug endpoint `GET /api/v2/test_db_audit` | `backend/app/main.py:165-198` | `GET /api/v2/test_db_audit` | None | V2 | Remove debug endpoint | None | Assert 404 | `PENDING` |
| `RBAC-002` | P1 | 35 endpoints missing `Depends(get_current_user)` / `require_permission` | `audit`, `calendar`, `compliance`, `deduction`, `ess`, `mss`, `payslip`, `reimbursement`, etc. | 35 endpoints | None | V1+V2 | Add `get_current_user` + `require_permission` | Ensure ESS/MSS/Admin roles keep expected access | 401 unauth, 403 wrong role | `PENDING` |
| `RBAC-003` | P1 | Manual attendance & correction routes only check `get_current_user` | `admin_attendance_routes.py:436`, `correction_log_routes.py:22`, `attendance_routes.py` | `PATCH .../manual`, `POST .../apply`, CRUD | None | V2 | Enforce `require_permission` + scope check | HR/Admin/Manager still able to perform authorized actions | Employee 403, HR/Admin 200 | `PENDING` |
| `DATA-001` | P2 | `BaseRepository` silently substitutes `now` for `effectiveFrom`; `Employee` lacks `dateOfJoining` | `employee/repositories/base_repository.py`, `annual_leave_reset.py` | Employee create/update | None | V2 | Reject empty `effectiveFrom`; fall back to `dateOfJoining` & `employee_employment_histories` | Existing records untouched | `test_phase2_data_integrity.py` | `IMPLEMENTED — VERIFIED` |
| `DATA-002` | P2 | Mixed `datetime.utcnow()`, `datetime.now()`, `datetime.now(timezone.utc)` | `employee_repository.py`, `sync.py`, `attendance_processor.py` | Multiple | None | V1+V2 | Standardize on `datetime.now(timezone.utc)` | None | Unit tests | `IMPLEMENTED — VERIFIED` |
| `ATT-001`..`004` | P3 | Dual `DirtyQueueService`, orphaned `process_batch()`, missing triggers | `dirty_queue_service.py`, `dirty_queue.py`, `correction_log_service.py`, `attendance_processor.py`, `scheduler.py` | Attendance/leave/shift/holiday routes | `attendance_dirty_queue` | V2 | Consolidate `DirtyQueueService`, wire `process_batch()`, add dedup/retry & triggers | Preserve original punches | Queue lifecycle integration test | `PENDING` |
| `REIMB-001`..`002` | P4 | `process_accounts_action` sets `APPROVED` instead of `PAYROLL_ELIGIBLE`; `claimId` vs `id` | `reimbursement_service.py`, `reimbursement/routes/router.py`, `payroll_input_builder.py` | Reimbursement & payroll | `reimbursement_claims` | V2 | Unify state machine & `id`/`claimId` | Existing claims compatibility | Full workflow + reapproval test | `PENDING` |
| `AUDIT-001` | P4 | Approvals overwrite status without `audit_logs` | `approval_service.py`, `leave.py`, `reimbursement_service.py` | Approval endpoints | `audit_logs` | V1+V2 | Append-only `approval_audit_logs` | None | Assert audit log created on approve/reject | `PENDING` |
| `PAY-ID-001` | P5 | Fragmented component IDs & synthetic IDs | `domain_models.py`, `payroll_processor.py`, `payslip_data_builder.py` | Payroll & payslip | `payrolls` | V2 | Canonical `salaryComponentId` + `componentCode` | Preserve historical payrolls | Payroll regression test | `PENDING` |
| `PAY-CALC-001`..`002` | P5 | Combined `pfAmount`/`esiAmount`; `float` vs `Decimal` rounding | `payroll_processor.py`, `payroll_calculation_service.py`, `payslip_pdf_compiler.py` | Payroll & payslip | `payrolls` | V2 | Separate EE/ER PF/ESI; `Decimal` `ROUND_HALF_UP` | Net pay unchanged | Comparison tests | `PENDING` |
| `JOB-001`..`002` | P6 | No distributed locks; non-idempotent `ANNUAL_LEAVE_RESET` | `scheduler.py` | N/A | `job_locks`, `job_executions`, `leave_ledgers` | V1+V2 | MongoDB lease lock + idempotent leave reset | Multi-worker safety | Duplicate run test | `PENDING` |
| `CTC-001` | P7 | Frontend-only CTC engine; unused backend `SalaryCalculationEngine` | `ctcCalculatorEngine.ts`, `salary_calculation_engine.py`, `ctc/` | `POST /api/v2/ctc/calculate` | None | V2 | Backend `CTCService` + parity tests | Preserve frontend until parity proven | Parity test | `PENDING` |
| `ORG-001` | P7 | Duplicate `Branch` models & `db.branchs` typo | `models.py`, `domain_models.py`, `test_holiday_calendar_e2e.py` | `/v2/organization/branches` | None | V1+V2 | Consolidate `Branch` model & fix typo | Preserve V1 routes | E2E test | `PENDING` |
| `CLEAN-002` | P8 | Root scratch scripts/dumps & `.bolt/` | Root directory, `docs/` | None | None | N/A | Safe archive/removal after verification | None | Build & tests | `PENDING` |
