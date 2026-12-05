# Approved Permission Attendance Reconciliation (Forensic Audit)

**Database:** `essl_production` (`cluster0.cctzxcn.mongodb.net`)
**Audit Period:** `2026-05-01` to `2026-12-05`
**Audit Mode:** Strictly Read-Only

## 1. Executive Summary
- **Total Approved Permissions Inspected:** 14 (out of 22 total Permission approvals; 4 `PENDING`, 4 `REJECTED`)
- **Correctly Applied:** 5 (`2026-11-12` emp `6`, `2026-11-16` emp `13`, `2026-11-19` emp `11`, `2026-11-23` emp `6`, `2026-11-30` emp `8`)
- **Approved but Completely Ignored:** 5 (all in October 2026, approved on `2026-10-31` **after** attendance was processed on `2026-10-15`–`2026-10-23`, with no recalculation triggered)
- **Incorrectly Applied on Leave:** 1 (`2026-10-22` emp `6`, `permissionConsumed: 210.0` on a full-day `Leave`)
- **Incorrect Late / Late-Increment Marks:** 2 (`2026-11-13` emp `6` `LateMin: 1, LateInc: True`; `2026-11-30` emp `6` `LateMin: 0, LateInc: True` — both stored with legacy uppercase `status: "PRESENT"`)
- **Half Day / LOP Discrepancy:** 1 (`2026-11-06` emp `13`, `fromTime: 05:30`, `toTime: 06:30` AM/PM mismatch outside `10:00–18:30` shift -> `Half Day`, `lopHours: 4.0`, `Low Effective Hours`)

## 2. Complete Reconciliation Table (14 Approved Permissions)

| Employee | Date | Permission | Approved At | Shift | Actual IN | Late Min | Perm Consumed (Ledger) | Actual Hrs | Status | LOP | Result |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `11` (`426002`) | `2026-10-21` | `14:00-15:00` | `2026-10-31 07:06` | `CHO001` | `None` | `0` | `0.0` | `0.0` | `PRESENT` | `0` | **Ignored** (approved after `processedAt` `2026-10-23`) |
| `8` (`425001`) | `2026-10-21` | `14:00-15:00` | `2026-10-31 07:06` | `CHO001` | `None` | `0` | `0.0` | `0.0` | `PRESENT` | `0` | **Ignored** (approved after `processedAt` `2026-10-23`) |
| `6` (`423001`) | `2026-10-08` | `14:00-15:00` | `2026-10-31 07:05` | `CHO001` | `None` | `0` | `0.0` | `0.0` | `PRESENT` | `0` | **Ignored** (approved after `processedAt` `2026-10-15`) |
| `6` (`423001`) | `2026-10-14` | `15:00-15:30` | `2026-10-31 07:05` | `CHO001` | `None` | `0` | `0.0` | `0.0` | `PRESENT` | `0` | **Ignored** (approved after `processedAt` `2026-10-16`) |
| `6` (`423001`) | `2026-10-15` | `17:30-18:30` | `2026-10-31 07:05` | `CHO001` | `None` | `0` | `0.0` | `0.0` | `PRESENT` | `0` | **Ignored** (approved after `processedAt` `2026-10-16`) |
| `6` (`423001`) | `2026-10-22` | `14:00-15:00` | `2026-10-31 07:05` | `CHO001` | `None` | `0` | `210.0` | `8.0` | `Leave` | `0.0` | **Applied on Leave** |
| `6` (`423001`) | `2026-11-13` | `10:00-10:30` | `2026-11-21 09:24` | `CHO001` | `10:31:03` | `1` | `120.0` | `7.63` | `PRESENT` | `0` | **Incorrect LateInc=True** |
| `6` (`423001`) | `2026-11-12` | `10:00-10:30` | `2026-11-21 09:24` | `CHO001` | `10:22:55` | `0` | `120.0` | `7.7` | `Present` | `0.0` | **Correctly applied** |
| `6` (`423001`) | `2026-11-23` | `10:00-10:30` | `2026-11-23 12:23` | `CHO001` | `10:27:18` | `0` | `120.0` | `1.0` | `PRESENT` | `0` | **Correctly applied** |
| `11` (`426002`) | `2026-11-19` | `10:00-11:30` | `2026-11-23 12:23` | `CHO001` | `None` | `0` | `90.0` | `0.0` | `PRESENT` | `0` | **Correctly applied** |
| `13` (`1089`) | `2026-11-16` | `10:00-11:00` | `2026-11-23 12:22` | `CHO001` | `10:40:14` | `0` | `120.0` | `7.39` | `Present` | `0.0` | **Correctly applied** |
| `13` (`1089`) | `2026-11-06` | `05:30-06:30` | `2026-11-24 10:55` | `CHO001` | `10:01:03` | `0` | `120.0` | `7.01` | `Half Day` | `4.0` | **AM/PM outside shift -> Half Day/LOP** |
| `6` (`423001`) | `2026-11-30` | `10:00-10:30` | `2026-11-30 05:12` | `CHO001` | `10:25:32` | `0` | `120.0` | `7.84` | `PRESENT` | `0` | **Incorrect LateInc=True** (`LateMin=0`) |
| `8` (`425001`) | `2026-11-30` | `17:30-18:30` | `2026-12-03 10:56` | `CHO01` | `09:49:56` | `0` | `60.0` | `7.38` | `Present` | `0.0` | **Correctly applied** |

## 3. Root Causes & Code References
1. **Approval-Triggered Recalculation Gap:** All 5 ignored October 2026 permissions were approved on `2026-10-31`, after `attendance.processedAt` (`2026-10-15`–`2026-10-23`).
2. **Stale/Legacy `PRESENT` Records:** `backend/app/services/policy_engine.py` (`evaluate_attendance`, lines 522–545) **does** adjust `adjusted_expected_in = p["end"]` and outputs `status: "Present"`. The `LateInc: True` anomalies on `2026-11-13` and `2026-11-30` occur on `status: "PRESENT"` records written prior to or outside the current `PolicyEngine` path.
3. **Monthly Ledger Stored in Daily Field:** `backend/app/attendance_v2/services/attendance_processor.py` (line 142) writes `ctx.get("permissionLedger", {}).get("consumedMinutes", 0)` into `attendance.permissionConsumed`, causing every permission day in a month to display the monthly cumulative total (e.g., `120.0`).
4. **Upsert Key Mismatch:** `attendance_processor.py` (line 168) upserts by `{"empId": employee_code, "date": ...}` rather than `employeeId`.
