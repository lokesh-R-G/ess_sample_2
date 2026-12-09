# 06 — Reimbursement and Approval Workflow Audit

**Audit Type:** Read-Only Workflow & Audit-Trail Audit  
**Repository:** `C:\ess\ess_sample_2`  
**Date:** 2026-12-08  

---

## Executive Summary

1. **Reimbursement State Machine Disconnected from Payroll (CRITICAL — CONFIRMED):** `process_accounts_action` sets `status = "APPROVED"`, whereas `payroll_input_builder.py` queries `status == "PAYROLL_ELIGIBLE"`. Accounts-approved claims are **never** picked up by payroll. Additionally, `accounts_modify_reimbursement` queries `{"claimId": claim_id}` while `ReimbursementService` stores `"id": claim_id`, causing 404s, and `get_hod_pending_claims` ignores `"PENDING_MANAGER_REVIEW"`.
2. **Approval Audit Logs Missing Across Most Modules (HIGH — CONFIRMED):** `ApprovalService`, `leave.py` (v1), and `ReimbursementService` overwrite status in-place without writing to `audit_logs` or `approvalHistory`.

---

## Findings

### REIMB-001: Accounts-Approved Reimbursements Never Become `PAYROLL_ELIGIBLE`
- **Issue ID:** `REIMB-001`
- **Severity:** CRITICAL
- **Status:** CONFIRMED
- **Exact File & Line References:**
  - `backend/app/reimbursement/services/reimbursement_service.py:115-120` (`process_accounts_action` sets `status = "APPROVED"` or `"REJECTED"`)
  - `backend/app/payroll/services/payroll_input_builder.py:187` (queries `status: "PAYROLL_ELIGIBLE"`)
  - `backend/app/payroll/routes/admin_payroll_routes.py:138,187` (references `status == "PAYROLL_ELIGIBLE"`)
  - `backend/app/payroll/services/payroll_processor.py:325-330` (updates to `status: "PAYROLL_INCLUDED"`)
- **Recommended Correction:** Set `status = "PAYROLL_ELIGIBLE"` (and `payrollEligible = True`) only upon final Accounts approval, validate prior status (`HOD_APPROVED` / `ACCOUNTS_REVIEW`), and record `approvedAmount`.

### REIMB-002: Accounts Modification Flow Broken (`claimId` vs `id` & Missing Manager Re-Review Queue)
- **Issue ID:** `REIMB-002`
- **Severity:** HIGH
- **Status:** CONFIRMED
- **Exact File & Line References:**
  - `backend/app/reimbursement/services/reimbursement_service.py:58,87` (stores `"id": claim_id`; `get_hod_pending_claims` queries `{"companyId": company_id, "status": "SUBMITTED"}` without `managerId` filter or `PENDING_MANAGER_REVIEW`)
  - `backend/app/reimbursement/routes/router.py:51-107` (`accounts_modify_reimbursement` queries `{"claimId": claim_id}` and sets `status = "PENDING_MANAGER_REVIEW"`)
- **Recommended Correction:** Unify on `id` (or `claimId`), include `PENDING_MANAGER_REVIEW` in manager pending queries, and filter `get_hod_pending_claims` by `managerId` (TEAM scope).

### AUDIT-001: Overwritten Approval History & Missing Append-Only Audit Logs
- **Issue ID:** `AUDIT-001`
- **Severity:** HIGH
- **Status:** CONFIRMED
- **Exact File & Line References:**
  - `backend/app/approval/services/approval_service.py:186-221` (overwrites `approval.status`; 0 `audit_logs` writes)
  - `backend/app/api/routes/leave.py:111-145, 189-205` (overwrites `status`; 0 `audit_logs` writes)
  - `backend/app/reimbursement/services/reimbursement_service.py:90-120` (overwrites `hodStatus`/`accountsStatus`/`status`; 0 `audit_logs` writes)
  - `backend/app/reimbursement/routes/router.py:87-99` (partial: writes `reimbursement_audit_logs` on modify only)
  - `backend/app/services/miss_punch_service.py:169` (writes `db.attendance_audit_logs`)
  - `backend/app/approval/services/revocation_service.py:64-190` (appends `approvalHistory` and writes `db.audit_logs`)
- **Recommended Architecture:** Introduce a shared append-only `approval_audit_logs` collection/service recording `requestId`, `entityId`, `entityType`, `actorId`, `actorRole`, `timestamp`, `previousStatus`, `newStatus`, `decision`, `remarks`, and `oldValues`/`newValues` on every state transition.

