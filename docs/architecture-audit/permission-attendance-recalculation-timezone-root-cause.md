# Forensic Root-Cause Report: Permission Attendance Recalculation & Timezone Audit

## 1. Confirmed Database Target
- **Database**: `essl_production_restore_test`
- **Host**: `cluster0.cctzxcn.mongodb.net`
- **Mode**: Strictly read-only investigation (no records modified, no recalculations executed).

## 2. Answers to Key Questions

### Q1. Why was the approved 16 November permission not applied?
- **Record**: `db.approvals` `_id: 6b042c56a5fe2016e58c385c` (`employeeId: "13"`, `employeeCode: "1089"`, `date: "2026-11-16"`, `fromTime: "10:00"`, `toTime: "11:00"`, `status: "APPROVED"`, `approvedAt: 2026-11-23T12:22:56.350Z`).
- **Attendance**: `processedAt: 2026-12-02T06:10:39.971207+00:00`, `approvalSnapshot` **contains** this permission, `workHours: 7.39`, `expectedWorkingHours: 8.0`, `actualStartTime: "10:00:00"`, `status: "Half Day"`, `lopHours: 4.0`, `lopReason: "Low Effective Hours"`.
- **Root Cause**: The attendance record was calculated on `2026-12-02` **before** `PolicyEngine._calculate_expected_schedule()` (`backend/app/services/policy_engine.py`) was updated to deduct approved `Permission` intervals from `expectedWorkingHours` and adjust `actualStartTime`/`actualEndTime`. `approvalSnapshot` was populated by `_apply_approvals()`, but `_calculate_expected_schedule()` did not yet read `approvedRequests` for `Permission`s.

#### Before / After Calculation Trace (Employee `13` on `2026-11-16`)
| Stage | Before Fix (Persisted `2026-12-02`) | After `PolicyEngine` Fix |
|---|---|---|
| Base Shift (`CHO001`) | `10:00`–`18:30` (`8.0h` net) | `10:00`–`18:30` (`8.0h` net) |
| Approved Permission | `10:00`–`11:00` (in `approvalSnapshot`, not deducted) | `10:00`–`11:00` (`1.0h` deducted) |
| `expectedWorkingHours` | `8.0` | `7.0` |
| `actualStartTime` / `actualEndTime` | `10:00:00` / `18:30:00` | `11:00` / `18:30` |
| `workHours` | `7.39` | `7.39` |
| Status / LOP | `Half Day` / `4.0` (`Low Effective Hours`) | `Present` / `0.0` |

### Q2 & Q3. Why was the 6 November permission stored/interpreted as `05:30–06:30`? Is it a frontend or backend timezone issue?
- **Record**: `db.approvals` `_id: 6b056cafe9b83b7c8bbe89d2` (`employeeId: "13"`, `date: "2026-11-06"`, `fromTime: "05:30"`, `toTime: "06:30"`, `remarks: "Going to birthday party."`, `createdAt: 2026-11-24T10:53:35.826Z`).
- **Evidence**: Across 16 sampled `Permission` approvals in `db.approvals`, all other 15 records store local IST wall-clock `"HH:MM"` strings (`10:00`–`10:30`, `14:00`–`15:00`, `17:30`–`18:30`, `18:00`–`18:30`).
- **Conclusion**: `fromTime`/`toTime` are stored as plain `"HH:MM"` strings without UTC conversion. `05:30`–`06:30` is **not** a systemic frontend/backend UTC conversion bug; it was submitted as `"05:30"`–`"06:30"` (likely user AM/PM selection error, e.g., `05:30 PM` = `17:30`).

### Q4. Is the multiple-permission resolver integrated into the production attendance calculation path?
- **Yes**: `AttendanceProcessor` (`backend/app/attendance_v2/services/attendance_processor.py`) calls `AttendanceContextResolver.resolve_context()` → `PolicyEngine(ctx)` → `PolicyEngine._calculate_expected_schedule()` → `PolicyEngine._resolve_approved_permission_intervals()`.

### Q5 & Q6. Does historical attendance require explicit recalculation? Which records are affected?
- **Yes**: Any historical attendance record processed before the `PolicyEngine` fix (e.g. `2026-12-02`) that has an `APPROVED` `Permission` in `approvalSnapshot` (such as Employee `13` on `2026-11-16`) retains the old `expectedWorkingHours` and `lopHours` until explicitly recalculated via `AttendanceProcessor`.

### Q7. Karthik C (`employeeId: "9"`, `employeeCode: "425002"`)
- `0` `Permission` approvals in `db.approvals`, `0` `leave_requests`, and `consumedMinutes: 0.0` in `permission_ledgers` (`2026-11`). No missing-identity permission records exist.
