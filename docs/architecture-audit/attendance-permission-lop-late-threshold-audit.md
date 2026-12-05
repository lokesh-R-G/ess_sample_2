# Attendance Permission, LOP Conversion & Late Threshold Audit

## 1. Multiple Approved Permissions
- **Authoritative Resolver**: `AttendanceContextResolver.resolve_context` (`backend/app/services/attendance_context_resolver.py`) queries `db.approvals` (`status: "APPROVED"`, `employeeId`) and passes all matching `approvedRequests` to `PolicyEngine`.
- **Calculation**: `PolicyEngine._resolve_approved_permission_intervals` (`backend/app/services/policy_engine.py`) retrieves all `APPROVED` `Permission` requests, clips each interval to `[shift_start, shift_end]`, sorts by start time, merges overlapping/adjacent intervals, and deducts the union duration from `expectedWorkingHours` while adjusting `actualStartTime`/`actualEndTime` only for boundary-overlapping permissions.

## 2. LOP Conversion Hours & Threshold Semantics
- **Daily Shortfall LOP** (`PolicyEngine.evaluate_attendance`):
  - `effectiveHours >= req_full` → `Present`, `lopHours = 0.0`
  - `effectiveHours >= req_half` (`expectedWorkingHours / 2.0`) → `Half Day`, `lopHours += lopHalfDayHours` (default `4.0`)
  - `effectiveHours < req_half` → `Absent`, `lopHours += lopFullDayHours` (default `8.0`)
- **Monthly Excess Permission LOP** (`PermissionLedgerService._calculate_ledger_state`, `backend/app/attendance_v2/services/permission_ledger_service.py`):
  - `free_allowance = monthlyPermissionHours * 60.0` (default `1.0h = 60m`)
  - `current_excess = max(0.0, consumed - free_allowance)`
  - `accumulated_excess = previous_carry + current_excess`
  - `lop_threshold = permissionLopThresholdMinutes` (default `240` min = 4 hours)
  - `lop_value = permissionLopValue` (default `0.5` LOP days)

## 3. Late Increment Threshold Semantics
- **Calculation** (`PolicyEngine.evaluate_attendance`, `backend/app/services/policy_engine.py`):
  - `effective_late_mins` is measured against `adjusted_expected_in` (after start-of-shift permission).
  - `late_occurrence = True` when `effective_late_mins > graceInMinutes` AND `effective_late_mins > lateInThresholdMinutes` (and `status == "Present"`).
  - `current_lates = monthly_late_count + 1`, `lateIncrementApplied = True`.
  - When `lateIncrementThreshold` (`inc_threshold`) is set: every `inc_threshold`-th late (`current_lates % inc_threshold == 0`) adds `lopHalfDayHours` (default `4.0`) and `halfDayCount += 0.5` with `lopReason = "Late Increment Threshold Reached"`.

## 4. Tests Executed & Results
- **Files**: `backend/app/tests/test_attendance_permission_calculation.py`, `backend/app/tests/test_attendance_lop_and_late_thresholds.py`
- **Command**: `python -m pytest app/tests/test_attendance_permission_calculation.py app/tests/test_attendance_lop_and_late_thresholds.py -v`
- **Result**: **12 passed** (`VERIFIED`).
