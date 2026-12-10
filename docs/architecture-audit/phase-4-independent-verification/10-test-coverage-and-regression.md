# Test Coverage and Regression

**Status:** Python execution BLOCKED; frontend build inconclusive.

All four functions in `backend/app/tests/test_phase4_reimbursement_workflow.py` use `AsyncMongoMockClient` and call `ReimbursementService` directly. They do not exercise FastAPI routes, permission dependencies, real MongoDB, payroll builder/processor, finalization or browser UI.

- `test_reimbursement_happy_path_and_payroll_eligibility`: checks service statuses/flag/approvedAmount, not payroll consumption.
- `test_reimbursement_rejections_never_enter_payroll`: Manager rejection only; no Accounts rejection or builder exclusion.
- `test_accounts_modification_requires_manager_reapproval_and_audit`: fixture manually changes status/amount; does not invoke modification route or prove original values.
- `test_unauthorized_manager_blocked`: service managerId check only, not authenticated HTTP/team/company RBAC.

## Commands / outcomes

| Command | Working directory | Start (IST, approximate) | Completion | Exit | Result |
|---|---|---|---|---:|---|
| `python -m pytest backend/app/tests/test_phase4_reimbursement_workflow.py -q --tb=short` | repo root | 2026-12-10 10:47 | immediate failure | 1 | Python WindowsApps executable unavailable; pytest never started |
| `.\.venv\Scripts\python.exe -m pytest backend/app/tests/test_phase4_reimbursement_workflow.py -q --tb=short` | repo root | 10:48 | immediate failure | 1 | launcher targets inaccessible Python 3.12 WindowsApps executable |
| `python -m pytest backend/app/tests/ -q --tb=short` | repo root | 10:48 | immediate failure | 1 | full suite NOT RUN, no counts/traceback |
| `npm run build` | repo root | 10:48 | interrupted after no further output | 1 | Vite transform started; outdated caniuse warning; inconclusive, not success |
| `npx tsc --noEmit` | repo root | — | — | — | NOT RUN |

No additional executable tests were added because no working Python interpreter was available to validate collection/execution; this is an audit gap. Prior 82 passed / 2 failed / 1 skipped is historical only. The concurrent employee creation, DOJ rule, and Redis skip baseline issues were not rerun; whether unchanged is unknown.
