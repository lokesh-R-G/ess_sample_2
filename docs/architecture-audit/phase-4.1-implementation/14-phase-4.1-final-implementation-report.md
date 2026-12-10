# Phase 4.1 Implementation Report (Interim)

Date: 2026-12-10. This is an interim implementation report; it does not declare Phase 4.1 complete.

## Completed work packages

WP-00 partially recovered the Python environment and installed approved test tools only in an isolated recovery venv. WP-01/02 implementation is in progress: trusted reimbursement contexts and exact-one identity resolver were added. WP-03 implementation includes strict actions, revision-bound transitions, financial source preservation and transactional audit path. WP-04/05 source changes capture expense-date liability and restrict payroll builder inclusion to final approved revision/cycle/company/amount. WP-06 added transactional payroll persistence, claim inclusion guard and mutable run recalculation marker. WP-08 updated ESS/Manager API contracts and amount display. The plan/readiness docs were corrected to remove mandatory `ACCOUNTS_REVIEW`, avoid new permissions and use a claim-level active-inclusion invariant.

## Verification

- AST parse: 13 changed backend Python files passed, exit 0 (syntax only).
- Focused pytest invocation against repository config: exit 1 at collection during cloud host DNS resolution; no database operation.
- Focused service + Manager/Accounts scope + finalization-marker suite: 21 passed, exit 0, 1.89 seconds (mongomock service/context evidence only).
- Legacy reimbursement policy-boundary test: 1 passed, exit 0, 1.05 seconds. Separate `test_reimbursement_stage5.py` is blocked at collection by missing APScheduler; no package was installed.
- Full backend suite: exit 1, 91 passed, 6 failed, 3 skipped, 685 warnings, 10.51 seconds pytest time. Four data-dependent integration failures came from the safe empty source override; two known failures are the mongomock transaction limitation and outdated DOJ fixture expectation. Previous reported baseline 82/2/1 is not a directly comparable run.
- Frontend typecheck: exit 2, 198 diagnostics; modified ESS/Manager reimbursement pages and Payroll Control reimbursement tab had no diagnostics; seven errors remain in `AdminPayrollControl.tsx`.
- Frontend build: Vite 8.1.5 stalled at transform start both in restricted and elevated execution; elevated attempt interrupted after about 90 seconds, exit 1. Browserslist warning not proven causal.
- Real Mongo transaction/concurrency/fault tests: BLOCKED. Browser flows: NOT RUN.

## Remaining work

Complete service/API tests in safe import configuration; execute all seven roles/scopes, V1/V2 parity, final amount reconciliation, retries and finalized protection; obtain isolated replica-set evidence; resolve/accept D-12 through D-19; finish Accounts/Payroll Control/attachment frontend integration; diagnose and close relevant TypeScript/build errors; complete migration dry run only in a disposable DB.

No `.env` changes, source database writes, live eSSL sync, Redis installation, source migrations, or Phase 5 work occurred. Phase 4 remains **NOT READY FOR CLOSURE**. Do not proceed to Phase 5 without explicit authorization.
