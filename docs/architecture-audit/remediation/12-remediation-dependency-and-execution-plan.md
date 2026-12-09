# 12 — Remediation Dependency and Execution Plan

**Audit Type:** Dependency-Aware Implementation Plan  
**Repository:** `C:\ess\ess_sample_2`  
**Date:** 2026-12-08  

---

## Phased Execution Sequence

### P0: Security and Authorization (Immediate — Blocking)
1. **Strip `passwordHash` & Fix Mass Assignment (`SEC-001`, `SEC-002`):**
   - Update `get_current_user` (`backend/app/dependencies.py`) to exclude `passwordHash`.
   - Add `ProfileUpdateRequest` schema and `UserResponse` to `admin.py` and `profile.py`.
2. **Remove Unauthenticated Debug Endpoint (`RBAC-001`):**
   - Delete `GET /api/v2/test_db_audit` in `backend/app/main.py`.
3. **Lock Down 35 Unauthenticated Endpoints & Manual Attendance (`RBAC-002`, `RBAC-003`):**
   - Add `Depends(get_current_user)` + `require_permission(...)` + scope checks to all 35 unauthenticated endpoints and `attendance_v2/routes/` (especially `admin_attendance_routes.py:436` and `correction_log_routes.py:22`).
4. **Frontend Global 401 Interceptor (`SEC-003`):**
   - Update `src/lib/api.ts` to clear `localStorage` and redirect on HTTP 401.

### P1: Data Integrity and Attendance
5. **Fix `dateOfJoining` & `effectiveFrom` (`DATA-001`, `DATA-002`):**
   - Remove silent `now` fallback in `employee/repositories/base_repository.py`; standardize `utc_now()`.
6. **Consolidate Dirty Queue & Wire Consumer (`ATT-001`–`ATT-004`):**
   - Remove `dirty_queue.py`, fix `correction_log_service.py` to call `push()`, wire `AttendanceProcessor.process_batch()` into scheduler, add deduplication/retry, and emit `push()` from attendance/shift/holiday/permission/leave routes.
7. **Add Distributed Locks & Job Idempotency (`JOB-001`, `JOB-002`):**
   - Add MongoDB `job_locks` + `job_executions` and make `ANNUAL_LEAVE_RESET` idempotent.

### P1: Reimbursement and Approval
8. **Fix Reimbursement State Machine (`REIMB-001`, `REIMB-002`):**
   - Set `status = "PAYROLL_ELIGIBLE"` on final Accounts approval, unify `id`/`claimId`, and include `PENDING_MANAGER_REVIEW` in manager queue.
9. **Append-Only Approval Audit Logs (`AUDIT-001`):**
   - Add shared `approval_audit_logs` service across `ApprovalService`, `leave.py`, and `ReimbursementService`.

### P1: Payroll Architecture and Calculations
10. **Separate Employee/Employer PF & ESI + Standardize Rounding (`PAY-CALC-001`, `PAY-CALC-002`):**
    - Split `pfAmount`/`esiAmount` on `Payroll` documents and standardize `Decimal` `ROUND_HALF_UP`.
11. **Canonicalize Payroll Component Identity (`PAY-ID-001`):**
    - Standardize on `salaryComponentId` + `componentCode` and replace synthetic IDs in `PayrollLineItem`.

### P2: CTC, Organization Consistency, and Cleanup
12. **Backend CTC Service (`CTC-001`):** Wrap `SalaryCalculationEngine` in `CTCService` and migrate `CTCRevisionCalculator.tsx`.
13. **Branch Model Consolidation (`ORG-001`):** Merge duplicate `Branch` models and fix `db.branchs` test typo.
14. **Repository & Docs Cleanup (`CLEAN-002`):** Archive root scratch scripts/dumps and `.bolt/`.

---

## Parallel Work Packages & Merge-Conflict Hotspots
- **Hotspot Files:** `backend/app/dependencies.py`, `backend/app/domain_models.py`, `backend/app/main.py`, `backend/app/scheduler/scheduler.py`.
- **Parallelizable Work Packages (after P0 `dependencies.py` lands):**
  - *Package A:* Attendance & Dirty Queue (`attendance_v2/`, `scheduler/`).
  - *Package B:* Reimbursement & Approval Audit (`reimbursement/`, `approval/`).
  - *Package C:* Payroll Calculations & Component ID (`payroll/`).
  - *Package D:* Frontend 401 & CTC (`src/lib/api.ts`, `src/utils/ctcCalculatorEngine.ts`).

