# Reimbursement State Machine

**Status:** PARTIALLY VERIFIED (source only; test execution unavailable).

| Current state | Action | Role / permission | Required scope | Result | Payroll eligible | Audit event | Invalid behavior |
|---|---|---|---|---|---|---|---|
| absent | Submit trip sheet | Employee / `reimbursement.create` | SELF | `SUBMITTED` | false | none | policy/odometer ValueError -> 400 |
| `SUBMITTED` | APPROVE / REJECT | Manager / `reimbursement.approve` | TEAM | `HOD_APPROVED` / `HOD_REJECTED` | false | HOD action | other states -> 400 |
| `PENDING_MANAGER_REVIEW` | APPROVE / REJECT | Manager / same | TEAM | `HOD_APPROVED` / `HOD_REJECTED` | false | HOD action | other states -> 400 |
| `HOD_APPROVED` | APPROVE | Accounts / `reimbursement.manage` | COMPANY | `PAYROLL_ELIGIBLE` | true | Accounts action | other states -> 400 |
| `HOD_APPROVED` | REJECT | Accounts / same | COMPANY | `REJECTED` | false | Accounts action | other states -> 400 |
| any existing | Accounts modification | Accounts / same | COMPANY | `PENDING_MANAGER_REVIEW` | false | modification | no status guard; included claims can reopen |
| `PAYROLL_ELIGIBLE` | payroll processing | payroll operator | company scope | `PAYROLL_INCLUDED` | no longer eligible | no reimbursement audit | status update not conditional |
| any | unknown action | Manager/Accounts | as above | rejection-shaped transition | false for Accounts | arbitrary action text | invalid values silently reject |

Additional declared/model states: `DRAFT`, `HOD_REVIEW`, `ACCOUNTS_REVIEW`, `ACCOUNTS_REJECTED`, `ACCOUNTS_APPROVED`, `PAYROLL_INCLUDED`. `APPROVED` is not emitted by this service. Status vocabulary in model comments is inconsistent with actual routes/service.

Evidence: `backend/app/reimbursement/services/reimbursement_service.py:102-180`; modification `backend/app/reimbursement/routes/router.py:51-100`; payroll selection `backend/app/payroll/services/payroll_input_builder.py:185-193`; payroll inclusion `backend/app/payroll/services/payroll_processor.py:324-334`. The matrix is source-observed, not end-to-end verified. No new statuses are proposed.
