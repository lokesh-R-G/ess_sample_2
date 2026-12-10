# V1 / V2 Compatibility

**Status:** PARTIALLY VERIFIED.

Phase 4 router is imported as `v2_reimbursement_router` and registered at `main.py:166` under `/api/v2/reimbursement`; reimbursement policy router is under `/api/v2/reimbursement-policy`. Existing reimbursement models and routes for cash voucher, trip sheet and ledger remain. No V1 reimbursement router registration was identified among the inspected main `/api/v1` includes. Frontend callers found point to V2.

Current workflow uses `reimbursement_claims`; legacy repository families reference other reimbursement entities/collections, suggesting coexisting representations. Complete legacy route registration, stored data schema and callers were not tested. Current statuses include `SUBMITTED`, `HOD_APPROVED`, `HOD_REJECTED`, `PENDING_MANAGER_REVIEW`, `PAYROLL_ELIGIBLE`, `REJECTED`, `PAYROLL_INCLUDED`; model comments contain additional states. No legacy code was changed. Compatibility remains unverified.
