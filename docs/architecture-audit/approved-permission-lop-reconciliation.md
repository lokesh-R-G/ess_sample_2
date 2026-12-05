# Approved Permission & LOP Reconciliation

**Database:** `essl_production` | **Audit Period:** `2026-05-01` to `2026-12-05`

## Matching Records (Approved Permission + `lopHours > 0` or `Half Day` / `Absent` / `LOP`)

| Employee ID | Employee Code | Date | Effective Shift | Approved Permission | Actual IN | Actual OUT | Actual Hours | Original Expected Hours | Adjusted Expected Hours | Attendance Status | LOP | Root Cause |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `13` | `1089` | `2026-11-06` | `CHO001` (`10:00–18:30`) | `6b056cafe9b83b7c8bbe89d2` (`05:30–06:30`) | `10:01:03` | `17:31:23` | `7.01` | `8.0` | `8.0` | `Half Day` | `4.0` | Permission outside effective shift (AM/PM entry `05:30–06:30` instead of `17:30–18:30`) |

**Total Matching Records:** 1 (Employee `1089` on `2026-11-06`). All other 13 approved permissions in `essl_production` have `lopHours: 0` (or `0.0`).
