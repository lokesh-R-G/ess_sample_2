# Phase 4 — Approval & Reimbursement Implementation Plan

**Repository:** `C:\ess\ess_sample_2`  
**Date:** 2026-12-09  

---

## Implementation Stages

1. **Canonical State Machine & Payroll Eligibility (`REIMB-001`):**
   - `SUBMITTED` → Manager `APPROVE` → `HOD_APPROVED` (or `REJECT` → `HOD_REJECTED`).
   - `PENDING_MANAGER_REVIEW` (after Accounts modification) → Manager `APPROVE` → `HOD_APPROVED` (or `REJECT` → `HOD_REJECTED`).
   - `HOD_APPROVED` → Accounts `APPROVE` → `PAYROLL_ELIGIBLE` (with `payrollEligible: True`, `approvedAmount` set); `REJECT` → `REJECTED`.
   - Validate prior status on every transition (reject invalid transitions with `ValueError` / `400`).
2. **Identifier & Queue Consistency (`REIMB-002`):**
   - Store both `"id": claim_id` and `"claimId": claim_id` on new claims, and query `{"$or": [{"id": claim_id}, {"claimId": claim_id}]}` in `accounts_modify_reimbursement` and `ReimbursementService` for full backward compatibility.
   - Update `get_hod_pending_claims()` to query `status: {"$in": ["SUBMITTED", "PENDING_MANAGER_REVIEW"]}` and filter to employees whose current `employee_employment_histories.managerId == hod_employee_id`.
3. **Append-Only Audit Trail (`AUDIT-001`):**
   - Insert an immutable event into `db.reimbursement_audit_logs` on every `process_hod_action` and `process_accounts_action` transition.
4. **Verification:**
   - Test full lifecycle (submit → manager approve → accounts modify → manager re-review → accounts final approve → `PAYROLL_ELIGIBLE`), invalid transitions, and audit log creation.
