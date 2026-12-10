# Frontend and API Integration Plan

**Status:** design only. Frontend compiler currently fails; attachment routes need separate reconciliation.

## Contracts and changes

- Preserve current V2 paths and request field names for valid action calls; change error behavior only for invalid/stale inputs (422/400 and 409 respectively).
- Expand `ReimbursementClaimResponse` with explicit safe financial fields: submitted inputs, calculatedAmount, proposed modification if approved by contract, approvedAmount, cycle/inclusion metadata. Do not return individual salary data.
- Stop UI from treating `id` as ambiguous; use canonical `claimId` when present with `id` compatibility fallback. Continue claimId in API path.
- Employee page should label amount as “Estimated / submitted” until approved, show approved amount after final approval, and show payroll inclusion/cycle state without calling it paid unless D-07 establishes settlement.
- Manager queue must show revised input/calculation after Accounts change, require explicit reapproval, and refresh stale claim after 409.
- Accounts page must display original and proposed values, mandatory reason, applicable calculation input, and final approved amount. Disable actions according to state for usability, while backend remains authoritative.
- Payroll Control/reimbursement tab should distinguish `approvedAmount` from calculated amount; salary confidentiality stays enforced by payroll RBAC/response allowlists.
- Add shared API error mapping for 401 (reauth), 403 (scope), 404 (missing/hidden claim), 409 (refresh/review current state), and request validation details. Refresh the queue after action and preserve form values on retriable errors.

## Attachments

Callers exist for `POST /v2/reimbursement/upload-attachment` and GET `/reimbursement/attachments/{id}` in employee and Manager UI; these were not found in `backend/app/reimbursement/routes/router.py` or route registration search. Before implementation, search all app routers and registered prefixes for alternate handlers, then decide whether this is a confirmed existing contract gap or out-of-scope legacy path. If absent, provide a separate work item to implement through existing attachment service/repository/storage and permission patterns; do not add inline storage logic to reimbursement service or weaken access. Test owner-only/authorized reviewer access, company/team scope, file size/type/base64 validation and orphan cleanup.

## Files

- **MODIFY:** `src/services/reimbursement.api.ts`, `src/pages/employee/Reimbursements.tsx`, `src/pages/employee/NewTripSheetModal.tsx`, `src/pages/admin/AdminReimbursementApprovals.tsx`, `src/pages/admin/payroll/tabs/ReimbursementDeductionTab.tsx`, `src/pages/admin/payroll/AdminPayrollControl.tsx` (confirm path), `src/pages/employee/Payslip.tsx` only for accurately labeled contract fields.
- **NO CHANGE:** auth base prefix unless path tests show mismatch; keep existing V1/V2 callers working.
- **CREATE only if missing after inventory:** contract tests or dedicated attachment route/service; no duplicate service if existing storage handler is located.

## Acceptance

Contract tests validate actual FastAPI OpenAPI routes and frontend request paths; typecheck has no newly introduced errors; browser run covers employee submit/list, Manager queue/action, Accounts modify/final approve, stale 409 refresh, finalized claim denial, attachments if in scope, payslip amount consistency.
