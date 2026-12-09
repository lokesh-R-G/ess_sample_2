# Phase 4 — Approval & Reimbursement Audit

**Repository:** `C:\ess\ess_sample_2`  
**Date:** 2026-12-09  

---

## Verified Defects

1. **`REIMB-001` (Disconnected Payroll Eligibility):**
   - `ReimbursementService.process_accounts_action()` (`backend/app/reimbursement/services/reimbursement_service.py:115-121`) sets `status = "APPROVED"`.
   - `PayrollInputBuilder` (`backend/app/payroll/services/payroll_input_builder.py:185-189`) queries `status == "PAYROLL_ELIGIBLE"`.
   - Accounts-approved claims are never picked up by payroll.
2. **`REIMB-002` (Identifier & Queue Mismatch):**
   - `ReimbursementService.create_trip_sheet_claim()` (`reimbursement_service.py:58`) stores `"id": claim_id` (not `"claimId"`).
   - `accounts_modify_reimbursement` (`reimbursement/routes/router.py:65,100`) queries `{"claimId": claim_id}`, causing 404s on claims created by `ReimbursementService`.
   - `get_hod_pending_claims()` (`reimbursement_service.py:85-88`) only queries `status: "SUBMITTED"`, ignoring `"PENDING_MANAGER_REVIEW"`, and does not filter by `hod_employee_id` (`managerId`).
3. **`AUDIT-001` (Missing Immutable Audit Logs):**
   - `process_hod_action()` and `process_accounts_action()` overwrite status in-place without writing to `reimbursement_audit_logs`.
