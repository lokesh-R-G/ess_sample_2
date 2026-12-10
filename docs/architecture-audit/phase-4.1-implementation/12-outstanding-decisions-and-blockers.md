# Outstanding Decisions and Blockers

## Pending decisions (not assumed)

| Decision | Pending question | Dependent work |
|---|---|---|
| D-12 | Dedicated Accounts reimbursement approval cutoff in existing Payroll Settings | Cycle assignment, late approval rules, final eligibility. |
| D-13 | Historical company reimbursement-only payment for transferred employees | Historical-company payroll consumption/payment. |
| D-14 | Full and Final Settlement when open; otherwise reimbursement-only payment | Termination payroll path. |
| D-15 | Historical Manager by default; authorized/audited reassignment when unavailable | Expense-date Manager approval and reassignment. |
| D-16 | Zero-value final approval prohibited; Accounts rejects instead | Zero-value handling. |
| D-17 | Decimal `ROUND_HALF_UP` to two decimal places | Final financial serialization/reconciliation. |
| D-18 | Payment confirmation outside Phase 4.1; never infer payment from payroll inclusion | Actual settlement confirmation. |
| D-19 | Reuse attachment infrastructure and restore missing authorized routes if absent | Upload/download handlers and UI contract. |

## Environment blockers

- No explicitly isolated transaction-capable MongoDB replica set is available. Concurrency, transaction, race and fault-injection work is BLOCKED.
- Test collection must be isolated from repository `.env` defaults; first invocation triggered configuration DNS lookup. Do not use configured source DB.
- Focused test attempt did not yield a completed summary. Full backend suite NOT RUN.
- Frontend typecheck exit 2 (198 diagnostics; modified reimbursement pages have no current diagnostics); production build stalled and was interrupted exit 1.
- Authenticated browser execution NOT RUN.

Proceed with independent code/source work, but do not claim closure while these remain.
