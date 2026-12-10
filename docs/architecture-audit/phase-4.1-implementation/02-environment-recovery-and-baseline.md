# Environment Recovery and Baseline

Date: 2026-12-10. Root and backend virtual environments previously pointed to a missing WindowsApps Python 3.12.10. The user authorized installing Python and rebuilding environments, then separately authorized isolated test-tool installation.

## Recovery

- Python 3.12.10 is available at the user install location.
- `backend/.venv_phase4_recovered` contains the exact runtime pins from `backend/requirements.txt` and test-only `pytest==9.1.1`, `pytest-asyncio==1.4.0`, and `mongomock-motor`. No requirements file was changed.
- After full-suite collection identified its existing `httpx` test dependency, `httpx` was installed only in this recovery venv with approval. No runtime requirements or project manifests were changed.
- The earlier `backend/.venv_phase4` install attempt was interrupted by a Windows file lock; it is not the active recovery environment.
- Original broken environments were not removed. `.env` and connection configuration were not edited.

## Database safety

Repository settings load `.env` at import time and instantiate a Mongo client in `backend/app/db/mongo.py`. A collection attempt using repository settings tried DNS resolution for the configured cloud cluster; it failed before a DB connection. No operation was performed against `essl_production`. With process-local localhost URI and database name `essl_itest_phase4_unit`, pytest collected 7 service tests (exit 0), but execution stalled before the first test body. Faulthandler located the stall in Python 3.12 Windows Proactor event-loop self-pipe creation (`socket.accept`); a selector-loop diagnostic stalled too. The focused run was interrupted, exit 1. No isolated MongoDB server/replica set or `ESSHRMS_PHASE4_TEST_MONGODB_URI` is configured. All real mutation/concurrency tests remain BLOCKED.

Do not invoke test commands with repository `.env` defaults. The process-local URI override is not a `.env` change and is not evidence of an available isolated database.

## Frontend results

| Command | Working directory | Result |
|---|---|---|
| `npm.cmd run typecheck -- --pretty false` | `C:\ess\ess_sample_2` | Final run exit 2, 198 diagnostics. Modified ESS/Manager reimbursement pages and `ReimbursementDeductionTab.tsx` have no current diagnostics; seven remain in `AdminPayrollControl.tsx`, with many other unrelated project diagnostics. |
| `npm.cmd run build` | `C:\ess\ess_sample_2` | Did not complete; Vite entered transform and emitted outdated Browserslist data warning, then stalled. Attempt was interrupted, exit 1. Warning is not proven causal. |

Start/completion wall-clock timestamps were not returned by the command runner; durations are recorded only where the runner reported them. Previous baseline reference: 82 passed, 2 failed, 1 skipped; it has not been independently rerun.
