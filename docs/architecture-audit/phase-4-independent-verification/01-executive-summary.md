# Phase 4 Independent Verification — Executive Summary

**Repository:** `C:\ess\ess_sample_2`  
**Audit date:** 2026-12-10  
**Scope:** Read-only source inspection and executable checks attempted. No application logic, environment, or database configuration was changed. No database mutation or live device synchronization was performed.

## Verdict: NOT READY FOR CLOSURE

Source inspection confirms pieces of the intended workflow exist, but material defects prevent closure. Payroll selects `PAYROLL_ELIGIBLE` claims but sums and writes `calculatedAmount`, not `approvedAmount`. Accounts modification writes top-level `amount`/`distanceKm` while payroll continues using calculated fields. The modification route does not constrain source status and can return a payroll-included claim to Manager review. Approval transitions and audit writes are separate, unguarded operations. Company-scoped Accounts queue routes omit company resource context and fail closed under COMPANY-only mappings.

## Counts

- Requirements inspected: 18 major groups from request sections 4–18.
- Verified end-to-end groups: 0 (Python tests could not launch; source alone is not VERIFIED).
- Partially verified: 12 groups by source inspection and partial frontend build attempt.
- Confirmed defects: 6 (5 HIGH, 1 MEDIUM); details in `11-confirmed-defects.md`.
- Concurrency: BLOCKED; no isolated real MongoDB execution.
- Browser workflows: NOT RUN.
- Backend suites: NOT RUN because Windows could not start configured Python.

## Execution results

- Focused pytest command and repository `.venv` launcher both exited 1 before pytest started. The venv launcher targets an inaccessible Python 3.12 WindowsApps executable.
- Full backend command `python -m pytest backend/app/tests/ -q --tb=short` exited 1 before pytest started; counts unavailable.
- `npm run build` started. Vite transform began and emitted the outdated Browserslist `caniuse-lite` warning, then produced no further output and had no visible node/npm process. It was interrupted to release the stuck command session; captured exit code 1. This is inconclusive, not a completed build failure or success.
- TypeScript-only compile and browser tests: NOT RUN.
- Real MongoDB concurrency tests: NOT RUN.

## Difference from previous report

The prior report says four focused tests passed and calls state transition, identifier compatibility, queue filtering and audit append verified. Current tests call service methods directly with `mongomock_motor`; they do not exercise registered API endpoints, RBAC dependencies, real MongoDB, payroll builder/processor, or Accounts modification route. The modification test manually updates the document as fixture setup. Current source shows the Accounts amount is not the amount Payroll consumes; route scope lacks company context; state/audit writes are non-atomic; and modifications have no finalized-state guard. Earlier claimed missing claimId and Manager queue filtering appear superseded in present source.

Do not close Phase 4 or proceed to Phase 5. See `12-phase-4-closure-checklist.md`.
