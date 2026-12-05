# Attendance, Permission, Leave, LOP & OD Business-Rule Audit

**Repository:** `C:\ess\ess_sample_2`
**Active Policy (`GENERAL_004`):** `graceInMinutes: 5`, `lateInThresholdMinutes: 3`, `lateIncrementThreshold: 3`, `minHoursForFullDay: 8.0`, `minHoursForHalfDay: 2.5`, `absentHoursThreshold: 2.0`, `lopHalfDayHours: 4.0`, `lopFullDayHours: 8.0`, `permissionMinutes: 180`, `monthlyPermissionHours: 1.0`, `rejectedLeaveAbsentLopDays: 2.0`.

## 1. Existing Implementation Flow
1. **Permission Submission & Validation:** `approval_service.py` canonicalizes `fromTime`/`toTime` via `parse_to_24h()`, validates `fromTime < toTime`, checks shift overlap via `AttendanceContextResolver` + `PolicyEngine`, and validates monthly limits via `PermissionLedgerService.validate_permission_limit()`.
2. **Attendance Evaluation:** `AttendanceProcessor.process_employee_attendance()` (`attendance_processor.py`) -> `PolicyEngine.evaluate_attendance()` (`policy_engine.py`).
3. **Monthly Aggregation:** `admin_attendance_routes.py` aggregates `lopHours`, `lopDays`, `halfDays`, and `permission` from persisted `attendance` documents.

## 2. Test Execution Results
- **Existing Suite (`$env:PYTHONPATH="backend"; python -m pytest backend/app/tests/ -v`):**
  - **55 passed, 2 failed** (`test_concurrent_employee_creation` due to `mongomock` not supporting `start_session`, and `test_doj_resolution_legacy_and_employment_history` due to legacy string DOJ).
  - All attendance, permission, LOP, and late-threshold tests (`test_admin_attendance_monitor.py`, `test_attendance_lop_and_late_thresholds.py`, `test_attendance_permission_calculation.py`) **PASSED**.
- **New Matrix (`$env:PYTHONPATH="backend"; python -m pytest backend/app/tests/test_business_rule_audit_matrix.py -v`):**
  - **4 passed** (`test_p01_p02_p05_p06_p11_p12_permissions`, `test_l01_l02_l03_l05_l07_late_thresholds`, `test_lv01_lv05_lv06_pl01_leave_and_combo`, `test_od01_od02_od03_od04_od05_od`) after correcting `_ctx()` to use `targetDate` and `approvedRequests` matching `PolicyEngine.__init__`.

## 3. Confirmed Policy Semantics
- `permissionMinutes: 180`: Maximum permission duration per request (minutes) in `PolicyEngine._get_approval_intervals()`.
- `monthlyPermissionHours: 1.0` (60 mins): Monthly free permission allowance before excess accumulation (`permissionLopThresholdMinutes: 240`, `permissionLopValue: 0.5`).
- `rejectedLeaveAbsentLopDays: 2.0`: Confirmed intentional policy for rejected leave without attendance punches.
- `attendance.permissionConsumed` stores monthly cumulative ledger minutes rather than daily permission minutes.
