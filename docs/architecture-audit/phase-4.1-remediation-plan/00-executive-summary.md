# Phase 4.1 — Reimbursement Integrity and Integration Remediation

**Repository:** `C:\ess\ess_sample_2`  
**Planning date:** 2026-12-10  
**Scope:** Plan only. No application logic, dependency, configuration, database, or historical record was changed. No DB connection or eSSL synchronization was performed.

## Planning verdict: READY FOR PARTIAL IMPLEMENTATION — SPECIFIC PREREQUISITES REMAIN

The existing Phase 4 service, router, collections, permission engine, payroll processor and UI remain the implementation base; preserve V1/V2 and reuse established services. Approved decisions D-01 through D-11 are consolidated in `19-approved-business-decisions.md` and are not reopened here. The executable plan, test traceability and readiness status are in `20-final-executable-implementation-plan.md`, `21-requirement-defect-test-traceability.md` and `22-implementation-readiness-report.md`. Specific prerequisites remain: Accounts cutoff mapping, historical-company payroll treatment for transferred/terminated employees, explicit-zero policy, two-decimal rounding mode, actual payment confirmation and attachment route registration. Real concurrency evidence also requires isolated replica-set MongoDB. This remains a plan only and does not authorize application changes.

## Revalidated source findings

The independent report's six defects are present in current source: missing collection context for COMPANY Accounts (and the equivalent TEAM Manager queue should be checked); action strings accept any value; `approvedAmount` is written but payroll uses `calculatedAmount`; transition and audit writes are separate and state updates are not conditional; payroll selection lacks period/company constraints and claim consumption lacks end-to-end idempotency; Accounts modification has no state/finalization guard. The frontend also calls attachment upload/download paths not registered in the audited reimbursement router; this is a separate contract discrepancy to inventory before scope is set.

## Proposed architecture

- Preserve the current `ReimbursementService`, reimbursement router, `reimbursement_claims`, `reimbursement_audit_logs`, RBAC permission mapping, `PayrollInputBuilder`, `PayrollProcessor`, payroll run lifecycle and current React pages.
- Add trusted collection authorization derived from the principal and authoritative current employment histories. Keep permission grant, scope authorization and query filtering separate.
- Keep external action payloads as the two current strings `APPROVE` and `REJECT`; reject all other/missing input both at schema and service boundaries.
- Preserve submitted/calculated/modified financial values; make the final Accounts `approvedAmount` the only amount consumed downstream. Do not backfill silently.
- Use conditional state transitions and a Mongo transaction for a claim state change plus its audit event, subject to topology support. For payroll, coordinate payroll version, line items and eligible claim reservation/inclusion in an idempotent transaction or a documented recoverable ledger pattern.
- Retain existing statuses unless product explicitly approves a new status. Record cycle/settlement metadata as fields, not a parallel workflow.

## Defects mapped to work

| Finding | Planned work |
|---|---|
| DEF-001 and suspected Manager queue context gap | 02 RBAC |
| DEF-006 | 03 action validation |
| DEF-002 | 04 financial contract + 05 payroll integration |
| DEF-003 | 06 state machine + 07 atomicity/audit |
| DEF-004 | 08 period policy + 09 settlement idempotency |
| DEF-005 | 10 finalized protection |
| Identifier ambiguity risk | 11 identity |
| Attachment route discrepancy | 12 contract inventory / separate scope decision |

## Execution order

Recover usable test/build environments first; implement trusted scope and action validation; agree and codify the financial contract; align Accounts modifications, state transitions, audit and transactions; define period ownership; implement payroll consumption and single-cycle settlement; protect finalized results; complete identity compatibility and UI changes; then execute API, replica-set concurrency, fault-injection, browser and regression suites. Dependencies and alternatives are in `15-dependency-and-execution-order.md`.

## Files and database

The main modifications are expected in `backend/app/reimbursement/routes/router.py`, `backend/app/reimbursement/services/reimbursement_service.py`, reimbursement request/response schemas, `backend/app/payroll/services/payroll_input_builder.py`, `payroll_processor.py`, relevant payroll route/read models, current `src/services/reimbursement.api.ts`, employee/Accounts pages, payslip display and payroll reimbursement tab. Reuse `backend/app/rbac/engine.py`, existing permission catalog and existing employment-history repositories/resolvers; alter RBAC engine only if a minimal collection authorization primitive cannot be expressed with a route-level dependency. Do not delete or deprecate legacy files in this phase without usage evidence.

Candidate indexes include unique normalized `claimId` after a read-only collision inventory, claim queue compound indexes, and possibly a settlement uniqueness key if embedded CAS is insufficient. Do not create indexes until duplicate groups and existing index definitions are reviewed on an isolated copy and production-safe rollout is approved. See file-level plan and migration plan.

## Environment evidence

Both `.venv` and `backend/.venv` `pyvenv.cfg` files point at Python 3.12.10 under WindowsApps; the referenced `python.exe` is a zero-byte file, PATH resolves only to the WindowsApps alias, and `py` is unavailable. This points to a broken/missing interpreter target, not demonstrated Codex sandbox denial. No Python installation was found by the limited standard-path check; do not reinstall until the full diagnostic procedure identifies an approved interpreter.

Node 24.16.0, npm 11.13.0, node_modules and local Vite/TypeScript shims are present. `npm run typecheck -- --pretty false` exited 1; a filtered rerun counted 214 TypeScript diagnostic lines, including `AdminReimbursementApprovals.tsx` using `distanceKm` absent from `ReimbursementClaimResponse`, plus numerous unrelated errors. A Vite debug build loaded configuration and began transforms, then stopped producing output for about ten minutes and was interrupted (exit 1). Process enumeration was denied; do not attribute this to the stale Browserslist warning. Detailed recovery steps are in `01-environment-recovery-plan.md`.

## Approval boundary

This artifact is a proposed plan only. It does not authorize business-logic changes, index creation, data migration, dependency installation, environment recreation, historical corrections, or Phase 5 work. Approved decisions are recorded in `19-approved-business-decisions.md`; the readiness verdict and unresolved prerequisites are in `22-implementation-readiness-report.md`.
