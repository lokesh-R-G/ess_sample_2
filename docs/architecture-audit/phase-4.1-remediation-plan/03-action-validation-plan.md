# Strict Approval Action Validation Plan

**Related finding:** DEF-006. **Priority:** P1. **Compatibility:** preserves current valid wire values.

## Current contract

`backend/app/reimbursement/routes/router.py:138-140` defines `ActionReq.action: str`; the V2 frontend sends exact `APPROVE` or `REJECT` (`src/services/reimbursement.api.ts:43-50`). `process_hod_action` and `process_accounts_action` use `action == "APPROVE"` and otherwise take rejection branch. Existing audited router is registered at `/api/v2/reimbursement`. Inventory all other reimbursement/approval callers before editing; preserve V1/V2 payload shape.

## Proposed behavior

- Define a shared string enum/Literal for the two exact uppercase actions in the request schema. Keep JSON field name and response shape unchanged. Pydantic should reject absent, null, wrong type, lowercase, whitespace-padded and unknown actions at HTTP validation (422; existing client should already handle non-2xx).
- Independently validate action in both service methods before any database read/write, so internal callers cannot rely only on FastAPI. Raise a dedicated domain validation error or existing `ValueError` mapped explicitly; do not convert unknown action to REJECT.
- No status change and no success audit event for invalid action. Whether rejected/invalid attempts are security-audited is a separate audit policy; do not write a “successful rejection” event.
- Keep action-specific status preconditions after action validation. Repeated valid action against stale prior state should return conflict under the state-machine package, not masquerade as malformed action.

## Files

- **MODIFY:** `backend/app/reimbursement/routes/router.py` (`ActionReq` and API error mapping).
- **MODIFY:** `backend/app/reimbursement/services/reimbursement_service.py` (service guards).
- **REUSE:** existing enum patterns in backend schemas if present; do not create another action framework.
- **NO CHANGE:** `src/services/reimbursement.api.ts` wire shape unless API inventory finds callers depending on invalid lowercase values; frontend currently uses the supported pair.

## Tests / acceptance

API tests: APPROVE/REJECT accepted for valid states; missing/null/int/empty/lowercase/`APPROVED`/arbitrary values rejected; invalid request produces unchanged claim and no success audit; direct service invocation with invalid action raises before writes; repeated valid request against stale state follows 409 policy. Contract tests exercise all registered reimbursement versions/callers found in route inventory.
