# 08 — Background Job Idempotency Audit

**Audit Type:** Read-Only Scheduler & Concurrency Audit  
**Repository:** `C:\ess\ess_sample_2`  
**Date:** 2026-12-08  

---

## Executive Summary

`AsyncIOScheduler` (`backend/app/main.py:73`, `backend/app/scheduler/scheduler.py`) runs 5 scheduled jobs with `max_instances=1` (in-process only), **no distributed locks**, **no job execution history**, and **non-idempotent** `ANNUAL_LEAVE_RESET` writes.

---

## Findings

### JOB-001: No Distributed Locks — Multi-Worker Deployment Duplicates All 5 Jobs
- **Issue ID:** `JOB-001`
- **Severity:** CRITICAL
- **Status:** CONFIRMED
- **Exact File & Line References:**
  - `backend/app/main.py:62-79` (`lifespan` calls `init_scheduler()`)
  - `backend/app/scheduler/scheduler.py:14-50, 241-247, 265, 305` (5 jobs: `ESSL_SHORT_SYNC`, `ESSL_RECOVERY_SYNC`, `ATTENDANCE_CALCULATION`, `DAILY_LEAVE_ELIGIBILITY`, `ANNUAL_LEAVE_RESET`)
  - `backend/app/scheduler/scheduler.py:308-315` (`schedule_user_sync_now` via `loop.create_task`)
  - `backend/app/services/auth_service.py:156` (`asyncio.create_task`)
  - `backend/app/scheduler/utils/worker.py:3-11` (`MongoSchedulerWorker` unimplemented stub)
- **Recommended Correction:** Add MongoDB lease/lock collection (`job_locks` with TTL index) or Redis distributed lock around every scheduled job.

### JOB-002: `ANNUAL_LEAVE_RESET` Non-Idempotent Ledger Creation & Missing Execution History
- **Issue ID:** `JOB-002`
- **Severity:** HIGH
- **Status:** CONFIRMED
- **Exact File & Line References:**
  - `backend/app/scheduler/scheduler.py:189-192, 222-239` (`db.leave_ledgers.insert_one(...)` without checking if `today.year` ledger exists; overwrites `expired` on `prev_year`)
  - `backend/app/scheduler/scheduler.py:76-77, 94-95, 113-114` (swallows `Exception` with log only; no retry/backoff; no `job_executions` collection)
- **Recommended Correction:** Add unique compound index `(employeeId, year, leaveType)` on `leave_ledgers`, use idempotent upserts, and record runs in `job_executions`.

