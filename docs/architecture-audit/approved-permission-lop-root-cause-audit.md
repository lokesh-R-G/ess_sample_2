# Approved Permission & LOP Root-Cause Audit

**Database:** `essl_production` (`cluster0.cctzxcn.mongodb.net`)
**Audit Mode:** Strictly Read-Only

## 1. End-to-End Calculation Flow
1. `AttendanceProcessor.process_employee_attendance()` ([attendance_processor.py](file:///C:/ess/ess_sample_2/backend/app/attendance_v2/services/attendance_processor.py#L80-L95)) resolves context via `context_resolver.resolve_context()` and instantiates `PolicyEngine(ctx)`.
2. `PolicyEngine.__init__()` resolves the effective schedule and calls `_resolve_approved_permission_intervals(start_dt, end_dt)` ([policy_engine.py](file:///C:/ess/ess_sample_2/backend/app/services/policy_engine.py#L138-L203)).
3. `_resolve_approved_permission_intervals()` clips each `APPROVED` Permission's `(fromTime, toTime)` to `[shift_start, shift_end]` (`clipped_start = max(p_start, shift_start)`, `clipped_end = min(p_end, shift_end)`), merges overlaps, and subtracts `perm_hours` from `expectedWorkingHours`.
4. `PolicyEngine.evaluate_attendance()` ([policy_engine.py](file:///C:/ess/ess_sample_2/backend/app/services/policy_engine.py#L510-L520)) compares `effectiveHours` against `minHoursForFullDay` (`8.0`) and `minHoursForHalfDay` (`2.5`) to classify `Present`, `Half Day` (`lopHours: 4.0`, `lopReason: "Low Effective Hours"`), or `Absent`.

## 2. Employee 1089 (`employeeId: "13"`) — `2026-11-06` Detailed Trace
- **Permission Document:** `_id: 6b056cafe9b83b7c8bbe89d2`, `status: "APPROVED"`, `approvedAt: 2026-11-24T10:55:24`, `requestData: {date: "2026-11-06", fromTime: "05:30", toTime: "06:30", conversionLeaveType: "CL"}`, `remarks: "Going to birthday party."`
- **Effective Shift:** `CHO001` (`10:00:00–18:30:00`, break `13:30:00–14:00:00`, original `expectedWorkingHours: 8.0`).
- **Raw Punches:** `inTime: 2026-11-06T10:01:03+05:30`, `outTime: 2026-11-06T17:31:23+05:30` (`workHours: 7.01`).
- **Cron Recalculation:** Retrieved the permission (`processedAt: 2026-12-04T12:41:50+00:00`, `approvalSnapshot` contains `6b056cafe9b83b7c8bbe89d2` with `appliedMinutes: 60.0`).
- **Why 4 Hours LOP Occurred:**
  1. `05:30–06:30` (5:30 AM – 6:30 AM) is **completely outside** `10:00–18:30`.
  2. In `_resolve_approved_permission_intervals()`, `clipped_end (06:30) > clipped_start (10:00)` evaluated to `False`, so `perm_hours = 0.0`.
  3. `expectedWorkingHours` remained `8.0` (not `7.0`).
  4. `workHours (7.01) < 8.0` triggered `Half Day` and `lopHours: 4.0` (`Low Effective Hours`).

## 3. Confirmed Root Causes vs. Potential Issues
- **Confirmed Root Cause 1 (Data / Validation Gap):** Permission submission does not validate that `(fromTime, toTime)` overlaps the employee's effective shift, allowing an AM/PM entry error (`05:30–06:30` instead of `17:30–18:30`) to be submitted and approved.
- **Confirmed Root Cause 2 (Snapshot vs. Engine Mismatch):** `approvalSnapshot` records `appliedMinutes: 60.0` even when `PolicyEngine._resolve_approved_permission_intervals()` clips the interval to `0.0` hours.

## 4. Recommended Corrections
1. Add shift-overlap validation on permission submission (warn or reject when `fromTime–toTime` has zero overlap with the effective shift).
2. Ensure `approvalSnapshot.appliedMinutes` reflects the actual clipped minutes used by `PolicyEngine` (not the raw requested minutes).
3. With user authorization, correct Employee `1089`'s `2026-11-06` permission to `17:30–18:30` (if confirmed with employee/manager) and recalculate `2026-11-06`.
