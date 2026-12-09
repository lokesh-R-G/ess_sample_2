# Phase 0 Existing Test Failures — Remediation Plan

**Repository:** `C:\ess\ess_sample_2`  
**Date:** 2026-12-09  

---

## 1. `test_concurrent_employee_creation`
- **Root Cause:** `EmployeeService.create()` calls `self.db.client.start_session()`, which `mongomock` does not support.
- **Recommended Fix:** Run concurrency/transaction tests against an isolated real MongoDB test instance (or add a conditional session wrapper only when `start_session` is supported by the test client, while keeping real MongoDB transactions in production).
- **Acceptance Criteria:** 5 concurrent `EmployeeService.create()` calls succeed with unique `employeeId` / `employeeCode` and 0 duplicate-key errors.

## 2. `test_doj_resolution_legacy_and_employment_history`
- **Root Cause:** `LeaveLedgerService._get_employee_doj()` returns `None` for legacy/employment-history DOJ fixtures.
- **Recommended Fix:** Inspect `LeaveLedgerService._get_employee_doj()` query filters (`isCurrent`, `deletedAt`, field names `dateOfJoining` / `dateOfJoin`) and align with the authoritative `employees` → `employee_employment_histories` fallback.
- **Acceptance Criteria:** `test_doj_resolution_legacy_and_employment_history` passes with `doj == date(2026, 3, 15)`.

## 3. `test_http_endpoints_revoke_and_decide`
- **Root Cause:** `app.main` imports `app.core.redis` (`import redis.asyncio as redis`), which is missing from the Python environment.
- **Recommended Fix:** Install `redis` in the Python environment (`pip install redis`), or make `RedisManager` import lazy/optional when Redis is disabled.
- **Acceptance Criteria:** `from app.main import app` succeeds and `test_http_endpoints_revoke_and_decide` passes end-to-end.
