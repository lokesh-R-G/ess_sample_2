# 04 — Attendance and Dirty Queue Audit

**Audit Type:** Read-Only Architecture & Data-Flow Audit  
**Repository:** `C:\ess\ess_sample_2`  
**Date:** 2026-12-08  

---

## Executive Summary

The attendance dirty-queue architecture is **critically broken**:
1. **Two incompatible `DirtyQueueService` implementations** exist (`dirty_queue_service.py` vs `dirty_queue.py`), causing a runtime `AttributeError` in `correction_log_service.py`.
2. **Orphaned consumer:** `AttendanceProcessor.process_batch()` is **never called** anywhere in `backend/app`, so queued dirty records are never processed.
3. **Missing integrations:** Generic attendance CRUD routes, shift/holiday changes, permission approvals, and direct leave routes do not push to `DirtyQueueService`.

---

## Findings

### ATT-001: Dual Incompatible `DirtyQueueService` Implementations & Runtime `AttributeError`
- **Issue ID:** `ATT-001`
- **Severity:** CRITICAL
- **Status:** CONFIRMED
- **Exact File & Line References:**
  - `backend/app/attendance_v2/services/dirty_queue_service.py:7-55` (`DirtyQueueService` using `AttendanceDirtyQueueModel`, methods `push()`, `get_pending_records()`, `mark_processing()`, `mark_completed()`, `mark_failed()`, `status="PENDING"/"COMPLETED"`)
  - `backend/app/attendance_v2/services/dirty_queue.py:15-43` (`DirtyQueueService` using `DirtyQueueModel`, methods `mark_dirty()`, `get_pending_batch()`, `mark_processed()`, `status="PROCESSED"`)
  - `backend/app/attendance_v2/services/correction_log_service.py:6,13,106` (imports from `dirty_queue_service.py` but calls `self.dirty_queue.mark_dirty(...)` which only exists in `dirty_queue.py`)
- **Recommended Correction:** Consolidate onto `dirty_queue_service.py` (`AttendanceDirtyQueueModel`), update `correction_log_service.py` to call `push()`, and deprecate/remove `dirty_queue.py`.

### ATT-002: Dirty-Queue Consumer `AttendanceProcessor.process_batch()` Is Orphaned
- **Issue ID:** `ATT-002`
- **Severity:** CRITICAL
- **Status:** CONFIRMED
- **Exact File & Line References:**
  - `backend/app/attendance_v2/services/attendance_processor.py:197-229` (`process_batch()` reads `dirty_queue.get_pending_records()` — **0 callers** in `backend/app`)
  - `backend/app/scheduler/scheduler.py:110-112` (`ATTENDANCE_CALCULATION` calls `processor.process_range(..., force=True)` instead of `process_batch()`)
- **Recommended Correction:** Wire `process_batch()` into a scheduled/worker job (with distributed lock) so `attendance_dirty_queue` records are actually consumed.

### ATT-003: Missing Duplicate Job Protection & Retry Handling
- **Issue ID:** `ATT-003`
- **Severity:** HIGH
- **Status:** CONFIRMED
- **Exact File & Line References:**
  - `backend/app/attendance_v2/services/dirty_queue_service.py:15-37, 51-55`
- **Actual Execution Flow:** `push()` always generates a new `uuid.uuid4()` and inserts without deduplicating `(employeeId, fromDate, toDate)` `PENDING` jobs. `mark_failed()` sets `status: "FAILED"`, and `get_pending_records()` only queries `status: "PENDING"`, leaving failed jobs permanently stuck.
- **Recommended Correction:** Upsert/deduplicate `PENDING` jobs by `(employeeId, fromDate, toDate)` and add `retryCount` + `nextRetryAt` backoff for `FAILED` jobs.

### ATT-004: Attendance-Modifying Routes Missing Dirty-Queue Integration
- **Issue ID:** `ATT-004`
- **Severity:** HIGH
- **Status:** CONFIRMED
- **Exact File & Line References:**
  - `backend/app/attendance_v2/routes/attendance_routes.py:13-42` (`POST /attendances/`, `PUT /attendances/{id}`, `DELETE /attendances/{id}` — no `DirtyQueueService` call)
  - `backend/app/attendance_v2/routes/admin_attendance_routes.py:529-538` (only pushes to `DirtyQueueService` when `request.status == "ABSENT"`; ignores `PRESENT`, `HALF_DAY`, `LOP`, `ON_DUTY`)
  - `backend/app/organization/routes/shift_routes.py` (shift changes — no dirty-queue trigger)
  - `backend/app/calendar/routes/router.py` (holiday changes — no dirty-queue trigger)
  - `backend/app/permission/routes/permission_approval_routes.py` (permission approvals — no dirty-queue trigger)
  - `backend/app/api/routes/leave.py` & `backend/app/api/routes/leave_v2.py` (direct leave routes — no dirty-queue trigger; only `ApprovalService` at `approval_service.py:245-251` pushes to `DirtyQueueService`)
- **Recommended Correction:** Emit `DirtyQueueService.push()` from all attendance CRUD, manual override (all statuses), shift, holiday, permission, and leave mutation paths.

