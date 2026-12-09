# Phase 0 Existing Test Failures — Root-Cause Audit

**Repository:** `C:\ess\ess_sample_2`  
**Date:** 2026-12-09  
**Command Executed:**
```powershell
python -m pytest backend/app/tests/test_employee_creation.py::test_concurrent_employee_creation backend/app/tests/test_leave_ledger_initialization.py::test_doj_resolution_legacy_and_employment_history backend/app/tests/test_leave_permission_revocation_workflow.py::test_http_endpoints_revoke_and_decide -v --tb=short
```
**Result:** `3 failed, 3 warnings in 8.90s` (exit code 1).

---

## 1. `test_concurrent_employee_creation`
- **File & Function:** `backend/app/tests/test_employee_creation.py:30`
- **Call Path:** `test_concurrent_employee_creation` → `EmployeeService.create()` (`backend/app/employee/services/employee_service.py:37`) → `self.db.client.start_session()`
- **Exception & Traceback:**
  `NotImplementedError: Mongomock does not support sessions yet` (`mongomock/mongo_client.py:182`)
- **Classification:** **Test / Mock Environment Defect** (deterministic). `EmployeeService.create()` uses MongoDB transactions (`start_session()`), which `mongomock` does not implement.

## 2. `test_doj_resolution_legacy_and_employment_history`
- **File & Function:** `backend/app/tests/test_leave_ledger_initialization.py:82`
- **Call Path:** `LeaveLedgerService._get_employee_doj()` (`backend/app/attendance_v2/services/leave_ledger_service.py`)
- **Failing Assertion:**
  `assert doj == date(2026, 3, 15)` → `AssertionError: assert None == datetime.date(2026, 3, 15)`
- **Classification:** **Application / Query Logic Defect** (deterministic). `_get_employee_doj()` returned `None` when resolving legacy / employment-history DOJ.

## 3. `test_http_endpoints_revoke_and_decide`
- **File & Function:** `backend/app/tests/test_leave_permission_revocation_workflow.py:121`
- **Call Path:** `from app.main import app` → `app/mail/routes/mail_rest_routes.py:9` → `app/core/redis.py:1` (`import redis.asyncio as redis`)
- **Exception & Traceback:**
  `ModuleNotFoundError: No module named 'redis'`
- **Classification:** **Environment Dependency Gap** (deterministic). The `redis` Python package is not installed in the active Python 3.12 environment.
