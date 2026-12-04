# Current Employee Resolution Audit (`isCurrent: true`)

## 1. Root Cause
The `employees` collection stores versioned employee documents where `employeeId` is the permanent UUID and `isCurrent` (`true` / `false`) distinguishes the active current record from historical versions.

In `EmployeeRepository.get_company_employees` (`backend/app/employee/repositories/employee_repository.py`), the initial `$match` stage (`status_match`) filtered by `deletedAt: None` and lifecycle deactivation status, **but omitted `"isCurrent": True`**. Because `GET /api/v2/payroll/cycles/{cycle_id}/attendance-ledger` delegates employee resolution to `EmployeeRepository.get_company_employees`, every historical employee document (`isCurrent: false`) was returned alongside the current document (`isCurrent: true`), producing duplicate employee rows in the Payroll Control attendance ledger.

## 2. Employee Identity Model
- **`employeeId`**: Permanent UUID identifying an employee across all historical and current records. Never regenerated or replaced.
- **`isCurrent`**:
  - `true`: Current operational employee record.
  - `false`: Historical versioned record.
- **Invariant**: Each active `employeeId` should have **exactly one** document with `isCurrent: true`.

## 3. Backend Files Modified
| File | Change |
| :--- | :--- |
| `backend/app/employee/repositories/employee_repository.py` | Added `"isCurrent": True` to `status_match` in `get_company_employees`. |
| `backend/app/payroll/routes/admin_payroll_routes.py` | Added `"isCurrent": True` to `db.employees.find(...)` and converted `$lookup` pipelines on `employees` to filter `isCurrent == True`. |
| `backend/app/payroll/services/bank_export_service.py` | Added `"isCurrent": True` to `self.db.employees.find_one({"employeeId": emp_id, "isCurrent": True})`. |
| `backend/app/payroll/services/payroll_export_service.py` | Added `"isCurrent": True` to `self.db.employees.find({"companyId": company_id, "isCurrent": True})`. |
| `backend/app/payroll/services/payroll_processor.py` | Added `"isCurrent": True` to `self.db.employees.find_one({"employeeId": employee_id, "isCurrent": True})`. |
| `backend/app/payroll/services/statutory_export_service.py` | Added `"isCurrent": True` to `self.db.employees.find({"employeeId": {"$in": employee_ids}, "isCurrent": True})`. |
| `backend/app/attendance_v2/jobs/annual_leave_reset.py` | Added `"isCurrent": True` to active employee cursor. |
| `backend/app/attendance_v2/routes/admin_attendance_routes.py` | Added `"isCurrent": True` to manager and employee `find_one` lookups. |
| `backend/app/attendance_v2/routes/permission_ledger_routes.py` | Added `"isCurrent": True` to `db.employees.find_one`. |
| `backend/app/attendance_v2/services/attendance_processor.py` | Added `"isCurrent": True` to employee `find_one` lookups. |
| `backend/app/attendance_v2/services/correction_log_service.py` | Added `"isCurrent": True` to active employee query. |
| `backend/app/attendance_v2/services/leave_ledger_service.py` | Added `"isCurrent": True` to employee `find_one` lookups. |

## 4. Data Integrity Findings (Staging `ess_db` Read-Only Check)
- **Total employee documents**: `4`
- **Documents with missing or null `isCurrent`**: `4`
- **Distinct `employeeId`s**: `2` (`EMP001` with 3 documents across 3 different `companyId`s; `TEST_EMP_999` with 1 document)
- **Employees with exactly 1 current record**: `0`
- **Employees with no current record**: `2`
- **Employees with multiple current records**: `0`
- **Inconsistent `companyId` for same `employeeId`**: `1` (`EMP001`)

> [!WARNING]
> Because all 4 staging documents in `ess_db` currently lack `isCurrent: true`, queries enforcing `isCurrent: true` will exclude them until staging seed/migration data is backfilled with `isCurrent: true` on the authoritative current record. No records were modified or deleted during this audit.

## 5. Regression Test Results
Added `backend/app/tests/test_current_employee_resolution.py` covering Tests A–G:
- **Test A**: Historical (`isCurrent=false`) + current (`isCurrent=true`) → returns only current.
- **Test B**: Multiple historical + 1 current → returns exactly 1.
- **Test C**: Multiple `employeeId`s with historical + current → returns 1 per `employeeId`.
- **Test D**: Only historical records (`isCurrent=false`) → returns `[]` (no silent fallback).
- **Test E**: Multiple `isCurrent=true` documents → detectable as integrity violation.
- **Test F**: Company isolation preserved with `isCurrent=true`.
- **Test G**: `get_cycle_attendance_ledger` returns 1 row per `employeeId` without historical duplicates.

Command: `python -m pytest app/tests/test_current_employee_resolution.py -v` → **7 passed**.

## 6. Frontend Verification
Inspected `src/pages/admin/payroll/AdminPayrollControl.tsx` and `src/services/payrollCycleApi.ts`. The frontend calls `GET /v2/payroll/cycles/{cycleId}/attendance-ledger` and renders `setAttendanceLedger(attendanceList)` directly without client-side deduplication workarounds or altered payroll/attendance calculations.
