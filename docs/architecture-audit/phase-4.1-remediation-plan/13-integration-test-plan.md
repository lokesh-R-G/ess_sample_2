# Integration and Regression Test Plan

Use current ESS/HRMS integration framework (`backend/app/tests/integration/ess_hrms`) and actual production services/resolvers/calculators. Dataset providers supply inputs, not reimplement business rules. Database policy loader currently creates `essl_itest_<run_id>` using configured client; verify its connection target is explicitly isolated before any writes. Guard against `essl_production` database name and refuse unsafe target. Never copy credentials into logs/reports. Mock tests cover pure validation only; real Mongo replica-set covers transactions/concurrency. Browser runs require local isolated API and synthetic identities.

| Test ID | Requirement | Input dataset | Actual path | Expected invariant | Layer | Dependencies |
|---|---|---|---|---|---|---|
| RBAC-01 | Employee SELF | A/B claims | FastAPI GET my claims | only principal employeeId returned | API/DB | isolated DB |
| RBAC-02 | Employee mutation isolation | another employeeId in payload/path | submit/action | server ignores/rejects peer identity | API | auth fixture |
| RBAC-03 | Manager TEAM | two managers/two teams/current histories | queue + action | only authoritative reports; cross-team 403 | API/DB | role maps |
| RBAC-04 | Accounts COMPANY across branches | A two branches, B separate | pending/list/action | A sees both A branches, never B | API/DB | trusted company fixture |
| RBAC-05 | Missing company context | Accounts no current company | list/action | fail closed, no global query | API | RBAC fixture |
| RBAC-06 | Role permission distinction | all seven role mappings | endpoints | only explicit permission+scope works | API | seeded mappings |
| RBAC-07 | Terminated history | terminated employee + old claims | self read/create | allowed own permitted read only | API | termination fixture |
| ACT-01 | Valid action | SUBMITTED/HOD_APPROVED | API then service | APPROVE/REJECT transition exactly once | API/service | isolated DB |
| ACT-02 | Invalid/missing actions | null, omitted, number, lowercase, unknown | API/service | validation error, no status or success event | API | schema |
| WF-01 | Normal lifecycle | submitted claim | submit->manager->accounts | only Accounts final approval creates eligibility | workflow | policy config |
| WF-02 | Manager rejection | submitted | API workflow | never eligible | workflow | — |
| WF-03 | Accounts rejection | HOD_APPROVED | API workflow | never eligible | workflow | — |
| WF-04 | Modification reason | blank/whitespace/value | Accounts PATCH | mandatory reason; originals retained | API/DB | financial contract |
| WF-05 | Reapproval sequence | changed amount/input | Accounts modify -> Manager -> Accounts | Manager queue gets it; reapproval returns to Accounts; no bypass | workflow | current history |
| FIN-01 | Approved differs from calculated | 600 requested/500 calc/350 approved | builder->processor | every payroll artifact = 350 | payroll integration | decision D-04 |
| FIN-02 | Missing/invalid approved amount | null, negative, NaN/infinity legacy docs | builder | excluded with explicit error/quarantine, no fallback | DB integration | legacy policy |
| FIN-03 | Modified calculation inputs | changed odometer/rate | calculator/service | current proposed calc recomputed, original preserved | service | policy loader |
| PER-01 | Period/cutoff | dates before/inside/after cycle and late approval | builder | only approved policy's period assignment | payroll integration | D-01/D-02 |
| PER-02 | Company transfer | history changes before/after expense | builder | liability follows approved transfer rule | DB integration | D-03 |
| CON-01 | Two Manager approvals | same claim, barrier | concurrent route calls | one conditional winner/event; loser 409 | real Mongo | replica set |
| CON-02 | Two Accounts approvals | same claim | concurrent calls | one final state/event | real Mongo | replica set |
| CON-03 | Accounts approve/reject | same claim | concurrent calls | one final state; no contradictory audit | real Mongo | replica set |
| CON-04 | Modify/action race | same claim | concurrent PATCH/approve | one valid ordered transition | real Mongo | replica set |
| AUD-01 | Audit insert fails | injected exception | transition txn | no committed state without audit | real Mongo | failpoint/mock wrapper |
| AUD-02 | Claim update fails | injected exception | transition txn | no successful audit-only event | real Mongo | failpoint |
| PAY-01 | Duplicate process | same cycle twice | payroll run processor | one active payroll and one inclusion | real Mongo | settlement design |
| PAY-02 | Partial failure/retry | fail at line insert/claim assign | processor retry | no duplicate payout/line; deterministic recovery | real Mongo | fault injection |
| PAY-03 | Draft recalc | active draft + same claims | recalculate | one active version; old draft traceable, same final amount | DB integration | payroll lifecycle |
| PAY-04 | Concurrent workers | overlapping employees/claim | two processors | each claim reserved once | real Mongo | replica set |
| PAY-05 | Subsequent cycle | already assigned/final claim | next cycle builder | no second inclusion | integration | D-07 |
| PAY-06 | Finalized protection | included/finalized claim | Accounts PATCH/reject | 409; historical payroll/payslip unchanged | API/DB | D-06 |
| ID-01 | Identifier ambiguity | id/claimId collision and duplicates | resolver/action | fail closed; no wrong-record mutation | DB integration | isolated collision fixture |
| API-01 | Routes/contracts | OpenAPI + TS client methods | registered app | methods/prefix/fields match; HTTP errors mapped | API/contract | FastAPI |
| UI-01 | ESS, Manager, Accounts | synthetic seeded workflow | browser | refresh, errors, correct displayed amount/status | browser | local app |
| VERS-01 | V1/V2 compatibility | legacy fixtures and callers | all registered endpoints | no route/status/identity regression | regression | route inventory |
| CONF-01 | salary confidentiality | company A/B payroll data | Accounts reimbursement/payroll reads | reimbursement reviewer sees no unauthorized individual salary | API | permissions |

## Baseline tests tracked separately

- `test_concurrent_employee_creation`: run against isolated real Mongo replica set; preserve production session transaction. Do not remove transaction logic or weaken test.
- `test_doj_resolution_legacy_and_employment_history`: source revalidation shows the fixture seeds `dateOfJoining` only on `employees` and expects it as DOJ, contradicting the approved history-only rule. `LeaveLedgerService._get_employee_doj` in `backend/app/attendance_v2/services/leave_ledger_service.py` reads current employment-history records and does not fall back to `employees`; it accepts history `dateOfJoin`/`effectiveFrom` aliases. Correct the fixture/assertion under the approved rule; confirm field aliases separately. Do not change resolver to restore employees fallback.
- `test_http_endpoints_revoke_and_decide`: preserve documented skip when Redis feature is absent; don't install Redis just for this test.

## Regression command set

After Python recovery: focused Phase 4.1 tests, existing Phase 4 reimbursement tests, approval/RBAC tests, payroll input/calculation tests, identity/employment-history tests, ESS/HRMS integration tests, then exact `python -m pytest backend/app/tests/ -q --tb=short` from repo root. Capture UTC/client-local start and end, exit code, passed/failed/skipped, warnings, traceback, and baseline comparison. Run `npm.cmd run typecheck -- --pretty false`, `npm.cmd run build`, then browser scenario suite separately. Never claim mocked concurrency verification.
