# Phase 4.1 Acceptance and Closure Checklist

Phase 4.1 is complete only after all applicable items have evidence, and remaining limitations are explicitly accepted by business and technical owners. Source existence alone is not proof.

## Current planning disposition (2026-12-10)

Planning verdict is **READY FOR PARTIAL IMPLEMENTATION — SPECIFIC PREREQUISITES REMAIN**. This checklist is a future acceptance gate, not a statement that requirements have passed. See `19-approved-business-decisions.md` for D-01..D-11, `20-final-executable-implementation-plan.md` for the implementation contracts, `21-requirement-defect-test-traceability.md` for proposed test evidence, and `22-implementation-readiness-report.md` for current statuses, command outcomes and blockers. No business logic or database was changed during planning. Do not proceed to Phase 5.

## Environment

- [ ] Supported Python interpreter path verified; backend virtual environment recreated only if required and pinned dependencies preserved.
- [ ] Python pytest focused/full suite run with exact command, working directory, timestamps, counts, warnings and exit code.
- [ ] Typecheck errors triaged; no new errors from Phase 4.1; `npm.cmd run typecheck -- --pretty false` successful or existing baseline formally accepted.
- [ ] Production build naturally completes with exit code 0; Vite stall root cause identified; stale Browserslist warning is not misreported as cause.

## Authorization and workflow

- [ ] All seven approved roles tested for permission AND scope; no new role/global grant.
- [ ] Employee SELF, Manager TEAM, Accounts COMPANY across branches verified through registered FastAPI endpoints and query filters; missing context fails closed.
- [ ] Terminated employee has permitted historical SELF read only.
- [ ] Valid APPROVE/REJECT works; missing/malformed/unknown action causes no mutation or success audit.
- [ ] Manager rejection, Accounts rejection, modification reason, mandatory Manager reapproval and final Accounts review verified.
- [ ] Stale/repeated transitions are conditional and return documented conflict behavior.

## Data and financial processing

- [ ] Submitted, calculated, Accounts-proposed, final approved and payroll-included amounts have distinct meanings and original values remain traceable.
- [ ] Changed calculation input recomputes under correct policy version; final `approvedAmount` consumed without silent fallback.
- [ ] Period/cutoff/company transfer policy approved and implemented; late claims follow decision.
- [ ] Missing/invalid legacy approved amount behavior is explicit; no silent backfill or calculatedAmount substitution.
- [ ] Payroll input, line items, payroll aggregate, snapshots, payslips, reports and exports reconcile exactly to approved amount.
- [ ] Draft recalculation and retries produce one active version and no duplicate settlement.
- [ ] Finalized payroll/payslip and included claim cannot be silently changed; any correction is explicit and authorized.

## Atomicity, identity, compatibility

- [ ] Claim state and audit event persist atomically or approved recoverable alternative is demonstrated.
- [ ] Real replica-set tests prove one concurrent winner and retry safety for approvals, modifications and payroll consumption.
- [ ] Fault injection covers both audit/state write failures and payroll partial failures.
- [ ] `claimId` and permanent `employeeId` lineage is consistent; conflicts fail closed; index migration follows duplicate inventory.
- [ ] All existing V1/V2 endpoints/callers and legacy record formats are covered; no unused code deleted without evidence.
- [ ] Accounts reimbursement response contains no unauthorized individual salary data.
- [ ] Attachment upload/download routes are reconciled and access-controlled or outstanding item is explicitly accepted.

## Regression and signoff

- [ ] Existing Phase 4 tests preserved and expanded; no weakening to get green.
- [ ] Full backend suite has no newly introduced failure; baseline employee-creation transaction, DOJ rule and Redis skip tracked separately.
- [ ] ESS/HRMS integration, API, database, browser and frontend contract layers pass or have written accepted limitations.
- [ ] No test/migration used configured `essl_production`; no live eSSL sync.
- [ ] Independent audit rechecks final code and reports all findings with exact paths/lines.
- [ ] Finance, HR/security, application/database owners approve closure.
- [ ] Phase 4 closure recommendation is issued separately. Phase 5 remains out of scope until explicit approval.
