# Forensic Audit: Approved Permissions & LOP (November 2026)

## 1. Confirmed Database Target
- **Database**: `essl_production_restore_test`
- **Host**: `cluster0.cctzxcn.mongodb.net`
- **Mode**: Read-only investigation (no records modified, no recalculation executed).

## 2. Case A — KARTHIK C (`employeeId: "9"`, `employeeCode: "425002"`)
- **Permission Approvals (`db.approvals`, `approvalType: "Permission"`)**: **0 records found**.
- **Permission Ledger (`2026-11`)**: `consumedMinutes: 0.0`, `freeAllowanceMinutes: 60.0`, `currentExcessMinutes: 0.0`, `lopGenerated: 0.0`.
- **Attendance Records**:
  - **2026-11-17**: `inTime: 10:21:50`, `outTime: 18:01:43`, `workHours: 7.16`, `expectedWorkingHours: 8.0`, `status: Half Day`, `lopHours: 4.0`, `lopReason: Low Effective Hours`, `approvalSnapshot: []`.
  - **2026-11-24**: `inTime: 10:32:38`, `outTime: 17:33:25`, `workHours: 6.51`, `expectedWorkingHours: 8.0`, `status: Half Day`, `lopHours: 4.0`, `lopReason: Low Effective Hours`, `approvalSnapshot: []`.
- **Verdict (Case A)**: **No permission was recorded** in `db.approvals` for either date. The `4.0` LOP hours on both dates are genuine `Low Effective Hours` penalties under the configured policy.

## 3. Case B — Employee `13` (`employeeCode: "1089"`)
- **Identity**: `employeeId: "13"`, `employeeCode: "1089"`, `isCurrent: true` (`_id: 6af5955c4ed981153b4bef84`).
- **Permission Ledger (`2026-11`)**: `consumedMinutes: 120.0`, `freeAllowanceMinutes: 60.0`, `currentExcessMinutes: 60.0`, `lopGenerated: 0.0` (excess below `240` min LOP threshold).

### Date 1: `2026-11-16`
- **Permission**: `_id: 6b042c56a5fe2016e58c385c`, `status: APPROVED`, `approvedAt: 2026-11-23T12:22:56.350Z`, `fromTime: 10:00`, `toTime: 11:00` (60 min).
- **Attendance**: `inTime: 10:40:14`, `outTime: 18:33:45`, `workHours: 7.39`, `expectedWorkingHours: 8.0`, `actualStartTime: 10:00:00`, `status: Half Day`, `lopHours: 4.0`, `lopReason: Low Effective Hours`, `processedAt: 2026-12-02T06:10:39`.
- **Root Cause**: The permission **was retrieved** into `approvalSnapshot`, but `processedAt` (`2026-12-02`) predated the `PolicyEngine` fix, so `expectedWorkingHours` was not reduced from `8.0` to `7.0` and `actualStartTime` was not moved to `11:00`.
- **Verdict**: **LOP is incorrect** under the configured policy (`7.39h >= 7.0h` adjusted). Re-running attendance calculation with the updated `PolicyEngine` will resolve this to `Present` with `0.0` LOP.

### Date 2: `2026-11-06`
- **Permission**: `_id: 6b056cafe9b83b7c8bbe89d2`, `status: APPROVED`, `approvedAt: 2026-11-24T10:55:24.933Z`, `fromTime: 05:30`, `toTime: 06:30` (60 min).
- **Attendance**: `inTime: 10:01:03`, `outTime: 17:31:23`, `workHours: 7.01`, `expectedWorkingHours: 8.0`, `status: Half Day`, `lopHours: 4.0`, `lopReason: Low Effective Hours`.
- **Root Cause**: The permission **was retrieved** into `approvalSnapshot`, but `05:30`–`06:30` falls **outside** the `CHO001` shift (`10:00`–`18:30`). Clipping to the shift window yields `0.0` hours.
- **Verdict**: Under the current stored times (`05:30`–`06:30`), the `4.0` LOP is consistent with out-of-shift clipping; however, `05:30`–`06:30` may reflect a UTC-vs-IST submission offset (`11:00`–`12:00` IST) requiring business confirmation.
