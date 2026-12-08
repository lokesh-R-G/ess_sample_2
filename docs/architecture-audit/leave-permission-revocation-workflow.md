# Leave & Permission Revocation Workflow

## 1. Architecture & State Transitions
Built on the existing `approvals` collection via [revocation_service.py](file:///C:/ess/ess_sample_2/backend/app/approval/services/revocation_service.py):
- `PENDING` + `now_ist < requested_start_ist` -> Direct revocation (`status: "REVOKED"`).
- `PENDING` + `now_ist >= requested_start_ist` -> Approval required (`status: "REVOCATION_PENDING"`).
- `APPROVED` (before or after start) -> Approval required (`status: "REVOCATION_PENDING"`).
- `REJECTED` / `REVOKED` / `CANCELLED` / `REVOCATION_PENDING` -> Rejected with HTTP `400`.

## 2. RBAC & Ledger Reversal
- Employees can only revoke their own requests (`employeeId` match).
- Employees cannot approve their own revocation (`403`).
- Only `reportingManagerEmployeeId` or `is_hr_admin` can approve/reject revocations (`403`).
- On `APPROVED` revocation, `leave_ledgers` (`consumed`, `availableBalance`) or `permission_ledgers` (`consumedMinutes`) are reversed idempotently (`ledgerReversed: true`), preserving all original documents and `approvalHistory`.

## 3. Test Results
- Command: `$env:PYTHONPATH="backend"; python -m pytest backend/app/tests/test_leave_permission_revocation_workflow.py -v`
- Result: **2 passed, 0 failed**.
