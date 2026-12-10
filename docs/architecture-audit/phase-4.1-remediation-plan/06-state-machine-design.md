# Canonical Reimbursement State Machine Design

**Status:** proposed using existing workflow statuses; no status creation approved.

## Existing status inventory

Observed service writes: `SUBMITTED`, `HOD_APPROVED`, `HOD_REJECTED`, `PENDING_MANAGER_REVIEW`, `PAYROLL_ELIGIBLE`, `REJECTED`, `PAYROLL_INCLUDED`. Model comments additionally name `DRAFT`, `HOD_REVIEW`, `ACCOUNTS_REVIEW`, `ACCOUNTS_REJECTED`, `ACCOUNTS_APPROVED`. `APPROVED` is not written by current Phase 4 service. Normalize use of existing values only after historical status inventory; do not mass-convert records.

## Transition table (intended)

| From | Action / role | Required scope / permission | To | Amount rule | Audit | Invalid/stale |
|---|---|---|---|---|---|---|
| none | employee submit / reimbursement.create | SELF | SUBMITTED | calculatedAmount created; approvedAmount unset/zero only if legacy schema requires | submission event policy | validation error, no claim |
| SUBMITTED | Manager APPROVE | TEAM/reimbursement.approve | HOD_APPROVED | no payroll amount | previous/new state | conflict 409 |
| SUBMITTED | Manager REJECT | TEAM/reimbursement.approve | HOD_REJECTED | payroll false | reason/actor/status | conflict 409 |
| PENDING_MANAGER_REVIEW | Manager APPROVE | TEAM | HOD_APPROVED | modified proposal retained; no eligibility | Manager reapproval event | conflict 409 |
| PENDING_MANAGER_REVIEW | Manager REJECT | TEAM | HOD_REJECTED | false | reason/event | conflict 409 |
| HOD_APPROVED | Accounts modify | COMPANY/reimbursement.manage | PENDING_MANAGER_REVIEW | preserve original; update proposed working inputs/amount and recalculate where inputs changed | original/proposed/reason/actor | allowed only before reserved payroll; otherwise conflict/decision policy |
| HOD_APPROVED | Accounts APPROVE | COMPANY | PAYROLL_ELIGIBLE | set approvedAmount from accepted final proposal | final approval event | conflict 409 |
| HOD_APPROVED | Accounts REJECT | COMPANY | REJECTED | approvedAmount not payable | reason/event | conflict 409 |
| PAYROLL_ELIGIBLE | Payroll assign once | payroll permission/company/cycle | PAYROLL_INCLUDED (existing) + cycle metadata | snapshot approvedAmount | payroll assignment event or transactionally linked payroll audit | stale/repeated claims excluded or same-cycle idempotent |
| PAYROLL_INCLUDED | later pay run | — | unchanged | no second settlement | no duplicate event | reject/skip with explicit reason |
| PAYROLL_INCLUDED | Accounts modify/reject | — | unchanged | historical amount immutable | attempted action policy | reject conflict; correction workflow only if approved |
| HOD_REJECTED / REJECTED | any approval | — | unchanged | not payable | no success event | conflict |

Unknown action must be schema/service rejected before database mutation. Repeated identical request returns 409 for stale state or idempotent same-result only if an explicit request/idempotency key is adopted; do not emit duplicate approval events. HOD rejection remains `HOD_REJECTED`, Accounts rejection `REJECTED` unless a historical status inventory proves another established value.

`PAYROLL_INCLUDED` currently conflates selected/included with actual paid settlement. Keep it for compatibility, add explicit assignment/settlement metadata only after decision D-07. State and audit update must occur transactionally with conditional prior-state predicate; all business services should call one transition method rather than duplicate status logic.
