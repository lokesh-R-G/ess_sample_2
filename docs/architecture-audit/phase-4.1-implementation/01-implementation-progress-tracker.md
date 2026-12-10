# Phase 4.1 Implementation Progress Tracker

As of 2026-12-10. Status terms are evidence based: NOT STARTED, DESIGNED, IMPLEMENTATION IN PROGRESS, IMPLEMENTED — UNVERIFIED, PARTIALLY VERIFIED, VERIFIED, FAILED, BLOCKED, DEFERRED.

| Work package | Status | Current evidence | Remaining exit evidence |
|---|---|---|---|
| WP-00 environment and baseline | PARTIALLY VERIFIED | Python 3.12.10 and pinned backend runtime installed in `backend/.venv_phase4_recovered`; frontend typecheck/build attempted. | Completed focused/full backend suite, successful frontend build or diagnosed failure, isolated DB guard. |
| WP-01 routes, RBAC, callers | IMPLEMENTATION IN PROGRESS | Reimbursement router now supplies trusted SELF/TEAM/COMPANY contexts and existing permission keys. | Endpoint matrix, all seven roles, V1/V2 and browser/API tests. |
| WP-02 canonical identity | IMPLEMENTED — UNVERIFIED | New exact-one `claimId`/legacy `id` resolver, conflict fails closed. | API and database conflict tests; read-only duplicate inventory. |
| WP-03 state, revision, financial contract | IMPLEMENTATION IN PROGRESS | Strict actions, CAS, revisions, mandatory modification reason, original values, policy recalculation, transaction boundary. | Executed service/API tests, fault injection, zero/rounding decisions D-16/D-17. |
| WP-04 historical liability and manager | IMPLEMENTATION IN PROGRESS | Expense-date history resolution and company snapshot; current-manager team authorization. | Transfer/termination payment decisions D-13/D-14 and historical manager decision D-15. |
| WP-05 cycle eligibility | PARTIALLY VERIFIED | Builder filters approved revision/company/cycle and approved amount; unassigned claims become review issues. | D-12 cutoff and actual cycle resolver integration. |
| WP-06 inclusion/idempotency/finalization | IMPLEMENTATION IN PROGRESS | Transactional processor persistence, claim assignment, recalculation markers, and finalization guard written; 3 unit checks pass. | Real replica-set races, failures, retries; active inclusion invariant and every finalization path. |
| WP-07 reconciliation | PARTIALLY VERIFIED | Payroll input and line items use final `approvedAmount`; payslip prefers persisted payroll total. | End-to-end reconciliation across exports/reports and D-17 rounding. |
| WP-08 frontend and attachments | PARTIALLY VERIFIED | ESS/Manager request contracts updated; typecheck executed with errors. | Build, browser/API flows, Accounts/Payroll Control UI, D-19 attachment decision. |
| WP-09 V1/V2 regression | PARTIALLY VERIFIED | Active V2 routes and frontend callers inventoried; legacy route modules are unregistered placeholders and were preserved. | Confirm external V1 callers and execute endpoint parity/regression tests. |
| WP-10 migration/release | DEFERRED | No migration or index changes performed. | Isolated duplicate inventory/rehearsal; separate authorization for source migration. |

Guardrails observed: `.env` unchanged; no source DB write; no Redis/eSSL sync; no Phase 5. See files 02–14 for evidence and blockers.
