# 03 — Frontend Input and Database Integrity Audit

**Audit Type:** Read-Only Data Integrity Audit  
**Repository:** `C:\ess\ess_sample_2`  
**Date:** 2026-12-08  

---

## Executive Summary

1. **Date of Joining (`dateOfJoining`) & `effectiveFrom` Silent Substitution (HIGH — CONFIRMED):** `Employee` models/schemas lack `dateOfJoining`, while `EmploymentHistory` has it. `BaseRepository.create()` and `BaseRepository.update()` silently replace missing/empty `effectiveFrom` with `datetime.now(timezone.utc)`.
2. **Inconsistent `datetime` Usage (MEDIUM — CONFIRMED):** Naive `datetime.utcnow()`, naive local `datetime.now()`, and timezone-aware `datetime.now(timezone.utc)` are mixed across models, repositories, and services.

---

## Findings

### DATA-001: `dateOfJoining` Missing from `Employee` Model & Silently Substituted via `effectiveFrom`
- **Issue ID:** `DATA-001`
- **Severity:** HIGH
- **Status:** CONFIRMED
- **Exact File & Line References:**
  - `src/services/employeeMappers.ts:73-87` (`employmentMapper.toBackend` sets `dateOfJoining: data.effectiveFrom` and `effectiveFrom: data.effectiveFrom`; `fromBackend` reads `data.effectiveFrom || data.dateOfJoining || ''`)
  - `backend/app/employee/models/employee.py` & `backend/app/employee/schemas/employee.py` (no `dateOfJoining`, `dateOfJoin`, or `effectiveFrom` field)
  - `backend/app/employee/models/employment_history.py:12` & `backend/app/employee/schemas/employment_history.py:11,29` (`dateOfJoining` exists only here)
  - `backend/app/employee/repositories/base_repository.py:23,31,107` (`data["effectiveFrom"] = data.get("effectiveFrom") or now` where `now = datetime.now(timezone.utc)`)
  - `backend/app/attendance_v2/jobs/annual_leave_reset.py:45` (reads `emp.get("dateOfJoining")` directly from `employees` collection)
  - `backend/app/attendance_v2/services/leave_ledger_service.py:16,45` (`_get_employee_doj` checks `emp.get("dateOfJoining") or emp.get("dateOfJoin")` and falls back to `employment_history`)
- **Actual Execution Flow:** If `effectiveFrom` is omitted, `None`, or `""`, `BaseRepository.create` / `update` silently substitutes `datetime.now(timezone.utc)`. Downstream, `annual_leave_reset.py` reads `dateOfJoining` from `employees` where it may not exist.
- **Recommended Correction:**
  1. Require explicit `dateOfJoining` / `effectiveFrom` validation on creation; do not silently substitute `datetime.now(timezone.utc)` when a user-entered date is expected.
  2. Standardize `dateOfJoining` lookup via a single shared helper reading `employment_history` (or syncing `dateOfJoining` onto `employees`).
- **Regression Tests Required:** Test creating employment history with an explicit `dateOfJoining` and with missing `effectiveFrom` (asserting validation error rather than silent `now` substitution).

### DATA-002: Mixed Naive (`datetime.utcnow()`, `datetime.now()`) and Aware (`datetime.now(timezone.utc)`) Timestamps
- **Issue ID:** `DATA-002`
- **Severity:** MEDIUM
- **Status:** CONFIRMED
- **Exact File & Line References:**
  - `backend/app/domain_models.py:440,441,465` (`Field(default_factory=datetime.utcnow)` — naive UTC)
  - `backend/app/api/routes/sync.py:48` (`datetime.utcnow() - timedelta(days=90)`)
  - `backend/app/employee/repositories/employee_repository.py:290` (`{"effectiveDeactivationDate": {"$gt": datetime.utcnow()}}`)
  - `backend/app/attendance_v2/services/attendance_processor.py:236` (`datetime.now()` — naive local)
  - `backend/app/approval/services/revocation_service.py:41,62,144` (mixes `datetime.now(IST)` and `datetime.now(timezone.utc)`)
- **Recommended Correction:** Standardize on timezone-aware `datetime.now(timezone.utc)` (via a shared `utc_now()` helper) across all models, queries, and services.

