# Attendance Permission Calculation Audit

## 1. Root Cause
In `backend/app/services/policy_engine.py`:
1. `PolicyEngine._calculate_expected_schedule()` resolved the base shift (`Regular`, `CUTOFF`, `Sudden Shift Change`, `Sudden Cutoff`) and `expectedWorkingHours`, **without** deducting approved `Permission` durations or adjusting `actualStartTime` / `actualEndTime` for shift-boundary permissions.
2. `PolicyEngine.evaluate_attendance()` evaluated `late_occurrence` against `raw_late_mins` (relative to the unadjusted shift start) rather than `effective_late_mins` (relative to the permission-adjusted expected punch-in).

## 2. Changes Implemented (`backend/app/services/policy_engine.py`)
- Added `_resolve_approved_permission_intervals(shift_start, shift_end)`:
  - Filters `self.approved_requests` for `status == "APPROVED"` and `approvalType == "Permission"`.
  - Clips intervals to `[shift_start, shift_end]` (ignoring permissions outside the shift).
  - Merges overlapping intervals so multiple/overlapping permissions are never double-counted.
- Updated `_calculate_expected_schedule()`:
  - Deducts `perm_hours` from `expected_hours` (`max(0.0, round(expected_hours - perm_hours, 4))`) **after** resolving Regular, Cutoff, Sudden Shift Change, and Sudden Cutoff expectations.
  - Adjusts `actualStartDt` / `actualStartTime` when a permission overlaps shift start, and `actualEndDt` / `actualEndTime` when a permission overlaps shift end; leaves both unchanged for mid-shift permissions.
- Updated `evaluate_attendance()`:
  - Evaluates `late_occurrence` using `effective_late_mins` (against `adjusted_expected_in`) so approved start-of-shift permissions do not trigger false late counts or LOP.

## 3. Regression Tests & Results
- **File**: `backend/app/tests/test_attendance_permission_calculation.py`
- **Command**: `python -m pytest app/tests/test_attendance_permission_calculation.py -v`
- **Result**: **9 passed** (`VERIFIED`) covering:
  - Full-day shift-start, shift-end, and mid-shift permissions (A, B, C, O)
  - 4h Cutoff/Half-day expected hours with 1h permission → 3h (D, N)
  - Pending, Rejected, Cancelled permissions ignored (E, F, G)
  - Overlapping permissions merged without double-counting (H)
  - Out-of-shift permissions ignored (I)
  - Regular, Cutoff, Sudden Shift Change, Sudden Cutoff hierarchy (J, K, L, M)
  - Idempotent recalculation and restoration on cancellation (P, Q, R)

## 4. Status Summary
| Component | Status | Notes |
| :--- | :--- | :--- |
| Permission-adjusted `expectedWorkingHours` & `actualStartTime`/`actualEndTime` | **VERIFIED** | Unit-tested in `PolicyEngine` across all shift types. |
| Late & LOP evaluation against adjusted expectations | **VERIFIED** | `effective_late_mins` used for `late_occurrence`. |
| Live Staging E2E Recalculation | **IMPLEMENTED BUT NOT TESTED** | Not executed against live staging DB/API in this turn. |
