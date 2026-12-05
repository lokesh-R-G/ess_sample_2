# Employee 13 (`1089`) — November 2026 Real-Data Attendance Replay

**Database Extracted (Read-Only):** `essl_production`
**Target Employee:** `employeeId: "13"`, `employeeCode: "1089"` (Deepika Jaganathan)
**Replay Period:** `2026-11-01` through `2026-11-30` (30 days)
**Engine Executed:** `AttendanceProcessor._process_employee_range()` -> `AttendanceContextResolver` -> `PolicyEngine.evaluate_attendance()` in an isolated `mongomock_motor` sandbox (`sandbox_emp13_nov_2026`).

---

## 1. Source Data Extracted
- `employees`: 2 versions (`isCurrent: true` resolved)
- `employee_employment_histories`: 1
- `attendance`: 30 existing November 2026 records
- `approvals`: 2 Permissions (`2026-11-06` `05:30–06:30`, `2026-11-16` `10:00–11:00`), 1 Leave (`2026-11-17` CL), 1 Miss Punch (`2026-11-07`)
- `leave_ledgers`: 3; `permission_ledgers`: 8
- `shifts`: 4; `special_days`: 5; `holiday_dates`: 8; `weekly_off_policies`: 5; `attendance_policies`: 1 (`GENERAL_004`); `leave_policies`: 1

## 2. Replay & Repeatability Results
- **Run 1:** Produced **30** daily attendance records.
- **Run 2 (Repeatability):** Produced **30** daily attendance records.
- **Run 1 vs. Run 2 Differences:** **0** (100% idempotent).

## 3. Existing vs. Replayed Comparison
- **Exact Matches:** **29 / 30** dates matched on `status`, `workHours`, `expectedWorkingHours`, `lopHours`, and `lateMinutes`.
- **Single Difference (`2026-11-08`):** `existingStatus: "Holiday"` vs `replayedStatus: "Week Off"` (`Holiday Calendar: None (0 dates)` in sandbox `AttendanceContextResolver` lookup; `lopHours: 0.0` in both).
- **November 6 (`2026-11-06`):** Replayed identically as `Half Day`, `workHours: 7.01`, `expectedWorkingHours: 8.0`, `lopHours: 4.0` because `05:30–06:30` is outside `10:00–18:30` (`appliedMinutes: 0.0`, `outsideShiftMinutes: 60.0`).

## 4. Sandbox Artifacts Generated
All artifacts are stored in `backend/app/tests/real_data_replay/employee_13_nov_2026/`:
- `source_data_manifest.json`
- `attendance_punches.json`
- `existing_attendance.json`
- `permissions_and_approvals.json`
- `leave_requests_and_ledger.json`
- `od_requests_and_approvals.json`
- `effective_schedules_and_policies.json`
- `employment_history.json`
- `replayed_attendance.json`
- `attendance_comparison.json`
- `monthly_attendance_report.csv`
- `replay_execution_log.txt`
