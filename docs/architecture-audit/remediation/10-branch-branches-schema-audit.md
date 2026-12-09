# 10 — Branch and Branches Schema Audit

**Audit Type:** Read-Only Schema & Scope Resolution Audit  
**Repository:** `C:\ess\ess_sample_2`  
**Date:** 2026-12-08  

---

## Executive Summary

`db.branches` is the single active MongoDB collection for branches, and `/v2/organization/branches` is the active API. However, two duplicate `Branch` Pydantic models exist (`models.py` and `domain_models.py`), and a typo (`db.branchs`) exists in an E2E test.

---

## Findings

### ORG-001: Duplicate `Branch` Pydantic Models & Test Collection Typo
- **Issue ID:** `ORG-001`
- **Severity:** LOW
- **Status:** CONFIRMED
- **Exact File & Line References:**
  - `backend/app/models.py:60` (`class Branch(BaseModel)`)
  - `backend/app/domain_models.py:28` (`class Branch(OrgBase)`)
  - `backend/app/dependencies.py:88` (resolves `user["branchId"]` from `db.employee_employment_histories.branchId` with `deletedAt: None`, `isCurrent: True`)
  - `backend/app/tests/test_holiday_calendar_e2e.py:92` (`db.branchs` typo)
  - `src/services/branchService.ts:16-28`, `src/services/organization.api.ts:8` (uses `/v2/organization/branches`)
- **Recommended Correction:** Consolidate `Branch` into a single canonical domain model, fix `db.branchs` in `test_holiday_calendar_e2e.py:92`, and preserve `/v2/organization/branches` and `branchId` scope resolution.

