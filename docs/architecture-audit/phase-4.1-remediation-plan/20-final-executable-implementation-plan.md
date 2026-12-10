# Phase 4.1 Final Executable Implementation Plan

Status: approved implementation reference; implementation is in progress. D-01 through D-11 are approved in `19-approved-business-decisions.md`. D-12 through D-19 remain pending. No source-database writes, migrations, live eSSL synchronization or Phase 5 work are authorized.

## 1. Current code anchors and evidence

| Area | Inspected code | Existing behavior that the implementation must replace or preserve |
|---|---|---|
| Reimbursement API | `backend/app/reimbursement/routes/router.py` | V2 submission/action/Accounts routes; list and action query paths do not consistently share a single canonical resolver/context filter. The Accounts modification request has `distanceKm`, `amount`, `modificationReason`. |
| Workflow service | `backend/app/reimbursement/services/reimbursement_service.py` | Claim creation writes `id` and `claimId`; action lookups use `$or` on both; action updates are not conditional on expected state/revision; Accounts approval currently derives amount using `amount or calculatedAmount or 0.0`; audit and state writes are separate. |
| Reimbursement schema/model | `backend/app/reimbursement/schemas/__init__.py`; `backend/app/reimbursement/models/reimbursement_claim.py` | Monetary values are floats; model includes `DRAFT`, `SUBMITTED`, `HOD_REVIEW`, `HOD_REJECTED`, `HOD_APPROVED`, `ACCOUNTS_REVIEW`, `ACCOUNTS_REJECTED`, `ACCOUNTS_APPROVED`, `PAYROLL_ELIGIBLE`, `PAYROLL_INCLUDED`; approved amount defaults to `0.0`. |
| Payroll inputs | `backend/app/payroll/services/payroll_input_builder.py` | Reimbursement selection is status-based and sums `calculatedAmount`; no complete approval revision, historical company, expense-period or inclusion-idempotency verification is present. |
| Payroll processor | `backend/app/payroll/services/payroll_processor.py` | Payroll documents and line items are written before reimbursement status changes to `PAYROLL_INCLUDED`; failure boundaries require transactional protection and retry verification. |
| Payroll routes/run lifecycle | `backend/app/payroll/routes/admin_payroll_routes.py`; `backend/app/payroll/services/payroll_run_service.py`; `backend/app/payroll/routes/payroll_run_routes.py` | Payroll run has lifecycle states including `DRAFT`, `PROCESSING`, `CALCULATED`, `ADMIN_REVIEW`, `FINALIZED`, `PUBLISHED`, `EXPORTED`, `CLOSED`; existing review/recalculation/version mechanisms should be reused only where semantics fit. |
| Payslip/reporting | `backend/app/payroll/services/payslip_data_builder.py`; `backend/app/payroll/services/payroll_export_service.py`; `backend/app/payroll/routes/admin_payroll_routes.py` | Reimbursement totals flow into payroll amount, payslip and reports; reconcile to final approved amount without fallback or duplicate representation. |
| Attachments | `backend/app/reimbursement/models/attachment.py`; `backend/app/reimbursement/repositories/attachment_repository.py`; `src/services/reimbursement.api.ts`; ESS and Manager pages | Frontend has upload/download callers; complete FastAPI registration inventory is a prerequisite before handler work under D-11. |

These are implementation anchors, not evidence that the end-to-end behavior is correct. Before coding, refresh line references against the approved checkout and record them in the implementation PR.

## 2. Target architecture and invariants

### 2.1 Canonical claim contract

Keep existing public identifiers and status strings. Add compatible revisioned data rather than replacing legacy fields:

```text
_id                         Mongo persistence key (internal)
claimId                     canonical immutable business key
id                          legacy compatibility alias
employeeId                  permanent employee identity
expenseDate                 expense/accounting date
companyIdAtExpense          historical liability company from employment history
branchIdAtExpense           historical branch where available
managerIdAtExpense           historical reporting manager where policy supports it
revision                     monotonically increasing financial/workflow revision
managerApprovedRevision      revision explicitly approved by Manager
accountsApprovedRevision    revision explicitly approved by Accounts
originalInputs               immutable submitted inputs
originalCalculation          immutable submitted calculation and policy/version inputs
revisedInputs                latest Accounts-edited calculation inputs, if any
revisedCalculation           result of actual configured calculation policy
proposedOverride             explicit proposed amount, reason, actor and timestamp
approvedAmount               final Accounts amount for the approved revision (Decimal)
payrollIncludedAmount        immutable snapshot amount for an inclusion version
paymentConfirmedAmount       amount supported by a payment confirmation event, if supported
payrollReviewIssue           review metadata, not a new reimbursement status
```

The fields above are a target contract, not permission to migrate/backfill. Keep original `amount`, `calculatedAmount`, `approvedAmount`, `id`, and status fields readable through a compatibility adapter while inventory proves each legacy shape. Never derive a missing final amount from legacy values.

### 2.2 Revision-bound approval state machine

Do not add new reimbursement statuses. Treat old status spelling as compatibility input; normalize actions internally without rewriting history.

| Current state | Action | Required permission / scope | Preconditions | Resulting existing status | Payroll eligibility | Audit event |
|---|---|---|---|---|---|---|
| DRAFT | Submit | `reimbursement.create`, SELF | Authenticated employee owns permanent employeeId; payload cannot set status/amount approval fields | SUBMITTED | No | claim_submitted |
| SUBMITTED | Manager approve | `reimbursement.approve`, TEAM | Authorized reporting team, not self, expected status + revision | HOD_APPROVED | No | manager_approved |
| SUBMITTED | Manager reject | `reimbursement.approve`, TEAM | Same as above; reason policy applied | HOD_REJECTED or existing `REJECTED` mapping after compatibility review | No | manager_rejected |
| HOD_APPROVED | Accounts reject | Existing `reimbursement.manage`, COMPANY | Exact revision and state CAS; opening detail is read-only | Existing rejected status | No | accounts_rejected |
| HOD_APPROVED | Accounts final approve | Existing `reimbursement.manage`, COMPANY | Manager-approved revision equals current revision; present valid amount; run/claim not finalized | PAYROLL_ELIGIBLE | Yes only when cycle eligibility is resolved | accounts_final_approved |
| HOD_APPROVED | Change inputs or propose override | Existing `reimbursement.manage`, COMPANY | Mandatory reason; original values retained; actual policy used for input recalculation | PENDING_MANAGER_REVIEW | No | accounts_modified |
| PENDING_MANAGER_REVIEW | Manager reapprove | `reimbursement.approve`, TEAM | Authorized expense-date reporting manager or approved reassignment; not self; current revision | HOD_APPROVED | No; Accounts review still required | manager_reapproved |
| HOD_APPROVED after modification | Accounts final review/approve | `reimbursement.manage`, COMPANY | Same revision as manager reapproval; final Accounts CAS | PAYROLL_ELIGIBLE | Yes subject to cycle checks | accounts_final_approved |
| Any non-final state | Invalid action/stale revision | Authenticated action permission and scope still required | Expected state/revision mismatch or prohibited transition | Unchanged; HTTP 409 for stale/transition conflict, 403/404 for unauthorized access per disclosure policy | No change | Rejected attempt record only if the established audit policy records denials; never a success event |
| PAYROLL_ELIGIBLE | Assign/include in editable draft | `payroll.calculate`, COMPANY | Exact final-approved revision; canonical claim; company/cycle eligibility; no active inclusion | PAYROLL_INCLUDED only when inclusion is committed; otherwise keep PAYROLL_ELIGIBLE | Inclusion is not settlement | payroll_included |
| PAYROLL_INCLUDED in editable draft | Financial revision | Both reimbursement and payroll authorization | Draft is mutable; CAS run version and claim revision; old snapshot retained | PENDING_MANAGER_REVIEW | No while reapproval pending | payroll_inclusion_invalidated + modification event |
| Any claim in finalized/closed run | Ordinary modification/rejection/reassignment | None; prohibited | Final payroll lock wins via serialized transaction/CAS | Unchanged | Existing finalized record remains | Denial/security event per policy |
| Included/finalized/published/exported | Payment confirmation | Existing authorized payment-evidence integration only | Reconcile to actual successful payment record | Do not create a reimbursement status unless existing supported payment contract requires it | Settled only by evidence, not status label | payment_confirmed with evidence reference |

The existing implementation's documented status set and every V1/V2 mapping must be inventoried before applying this table. `PENDING_MANAGER_REVIEW` and `REJECTED` are compatibility/status values referenced by this approved workflow; do not add another status to make gaps disappear.

Opening a reimbursement detail page is read-only. The direct operational path is `HOD_APPROVED` to the Accounts decision; no mandatory `ACCOUNTS_REVIEW` transition is introduced. Scope alone does not grant permission. Accounts modifications use the existing `reimbursement.manage` permission; no new permission is added by this plan.

## 3. Service and API contracts

### 3.1 Shared authorization and resolver

1. Add/reuse one service-level authorization context builder called by every V1/V2 route. Require both named permission and data scope. Global scope does not infer approval permission.
2. Employee SELF filters by authenticated `employeeId`; reject supplied mismatching employee ID. Terminated users receive only the approved historical SELF read-only subset.
3. Manager TEAM scope resolves authoritative current employment-history/reporting records using permanent `employeeId`; reject self approval and fail closed for missing/ambiguous team/company. Historical manager for an expense-date claim must be used only if business policy and active assignment support it; otherwise an approved reassignment is required.
4. Accounts COMPANY filters by allowed historical expense company, across that company's branches; never accept request company/branch/employee as authority. Empty or failed company resolution returns no rows/403, never global access.
5. Resolve `claimId` by querying all candidate matches for canonical `claimId` and legacy `id`; exactly one document is required. Zero is 404, multiple is conflict/manual review. `_id` is never accepted as a substitute public claim key unless a separately approved internal-only endpoint requires it.

### 3.2 Request payloads

Keep existing endpoint paths and methods for compatibility. Validate strict enums and reject unknown action values; no string other than `APPROVE` or `REJECT` can fall through as rejection.

```json
POST /v2/reimbursement/approvals/{claimId}/action
{ "action": "APPROVE|REJECT", "reason": "...", "expectedRevision": 3 }

POST /v2/reimbursement/accounts/{claimId}/action
{ "action": "APPROVE|REJECT", "reason": "...", "expectedRevision": 3 }

PATCH /v2/reimbursement/claims/{claimId}/accounts-modify
{
  "mode": "INPUTS|OVERRIDE|INPUTS_AND_OVERRIDE",
  "expectedRevision": 3,
  "inputs": { "distanceKm": "...", "...": "..." },
  "overrideAmount": "...",
  "modificationReason": "..."
}
```

`INPUTS_AND_OVERRIDE` recalculates inputs first and binds the explicit override proposal to that new revision. A subsequent input edit invalidates the proposal. Proposed override is never itself final `approvedAmount`. Legacy action callers may omit revision only for records that have never been revised, under an explicitly bounded compatibility path; revised records require it. Return current state/revision only to authorized callers. Use 409 for stale state/revision; preserve established 401/403/404 behavior.

### 3.3 Audit event contract

Append exactly one event for each successful transition in the same database transaction as the state update. Required fields: event ID, canonical claimId, employeeId, historical companyId, actor ID and role, action, prior/new status, prior/new revision, original and changed financial values when applicable, mandatory reason, timestamp in UTC, request/correlation ID, payroll cycle/run/version for inclusion changes. Denials are never recorded as successful events. The application exposes insert-only audit behavior; direct database administrators remain outside application immutability guarantees.

## 4. Eligibility and payroll algorithm

Run as a deterministic service, not duplicated route logic:

```text
1. Resolve exactly one claim by canonical claimId; require status PAYROLL_ELIGIBLE.
2. Require accountsApprovedRevision == revision == managerApprovedRevision.
3. Require final Accounts approval event for this revision and present, valid approvedAmount.
   Missing/invalid -> exclude and record review issue; do not fallback or backfill.
4. Resolve exactly one employment-history interval for employeeId containing expenseDate.
   Set liability company/branch from that interval. Missing/overlap -> exclude and review.
5. Load that historical company's actual payroll configuration and candidate cycles.
6. Apply the configured final-Accounts-approval cutoff to final approval timestamp.
   Select the earliest chronologically eligible cycle whose company matches and whose run is mutable;
   stable cycleId tie-break. Never reopen a prior/finalized cycle.
7. If no cycle is eligible, leave status PAYROLL_ELIGIBLE, without payrollCycleId/inclusion;
   write a review issue and expose in the existing authorized review surface.
8. If already included for same claimId + cycle + revision, return idempotent existing inclusion.
   If active inclusion exists for another cycle, fail closed for manual review.
9. In a transaction, CAS claim and run version, create one line keyed by claimId+cycleId+revision,
   snapshot approvedAmount as payrollIncludedAmount, append audit, then commit inclusion state.
10. Payroll calculation, persistence, payslip, report and export use the same final snapshot amount.
    Draft recalculation creates/replaces an active payroll version while retaining prior snapshots;
    it never creates multiple actual payments.
```

The inspected `PayrollSettings` exposes employee submission and manager approval cutoff settings and a payroll lock date, but no dedicated Accounts final-approval cutoff was identified. Do not silently interpret the manager cutoff as Accounts cutoff or use `Date.now()` as a policy. Confirm whether payroll lock date is the approved cutoff or add an explicit setting in the existing payroll-settings contract. If the required company or payroll mechanism cannot include a former/transferred employee whose expense company differs from current employee company, stop and submit a separate D-03 payment design; do not charge the current company.

For explicitly approved zero amounts, store zero distinctly from missing and permit inclusion only if Finance confirms zero is a valid final decision; the payable line may be zero but is not evidence of settlement. Until that confirmation, treat explicit zero as manual review. Proposed rounding is `Decimal(str(input))`, preserve calculation precision, quantize approved currency amount to 0.01 using Finance-confirmed rounding (proposal: `ROUND_HALF_UP`); persist with Decimal-compatible BSON representation and serialize consistently to API clients.

## 5. Transactions, CAS, idempotency and finalization

- Use replica-set Mongo transaction boundaries for every state+audit operation and claim+payroll inclusion/version mutation. On unsupported sessions, fail closed; never silently fall back to sequential writes.
- Approval/modification CAS filter includes canonical identity, expected prior status, expected revision, and not-finalized run condition where applicable. A zero-match update is a stale conflict.
- Finalization and claim modification serialize through a conditional run-version/state write in the same transaction. Whichever commits first determines the outcome: modification first invalidates the draft and blocks finalization until recalculation; finalization first makes later ordinary modification fail.
- Unique/idempotency design: enforce at most one active inclusion per canonical `claimId` across every cycle and revision (for a ledger, prefer a partial unique index on canonical claim identity where active is true, or use an equivalent authoritative transactional claim-assignment invariant). Multiple inactive historical draft snapshots remain allowed; finalized inclusions cannot be reassigned. Do not create indexes until read-only duplicate inventory and isolated rehearsal are complete.
- Repeated same HTTP request must return the same resulting state/inclusion and must not duplicate audit success events or payout lines. Where request ID idempotency is already supported, use it; otherwise stable transition identity is claimId + action + expectedRevision + resulting state.
- Fault injection proves rollback for state-success/audit-failure and audit-first/state-failure. Payroll line, claim inclusion and run version failures also roll back as one unit.

## 6. Frontend integration plan

Preserve V1/V2 API clients and callers. Update `src/services/reimbursement.api.ts`, ESS `src/pages/employee/Reimbursements.tsx` and submission form, Manager approval page `src/pages/admin/AdminReimbursementApprovals.tsx` (verify its actual role/route ownership), Accounts review/modification page, Payroll Control reimbursement tab, and payslip/report views. Track current endpoint paths from the service client; reconcile upload/download URL prefix and registered route before coding. UI must send canonical claimId, action enum, expected revision, explicit modification mode and required reason; display original/revised/proposed/final values distinctly. Refresh queues after success; show 409 conflict and reload; handle 401/403/404, loading and network errors. UI gating is usability only; backend remains authoritative. Browser workflows must be run separately from TypeScript compilation/build.

## 7. Work packages and dependency order

| WP | Work | Main files/areas | Depends on | Exit evidence |
|---|---|---|---|---|
| WP-00 | Recover/verify existing test environment without changing `.env` or dependencies | existing Python env, package scripts | none | executable commands and isolated Mongo URI verified without source DB writes |
| WP-01 | Route/caller, V1/V2, attachment, RBAC and data inventory | reimbursement routes, app router, permission dependencies, frontend clients/pages | WP-00 | registered endpoint/caller map and scope matrix |
| WP-02 | Identifier resolver and fail-closed collision behavior | reimbursement service/repositories, legacy adapters | WP-01 | exact-one resolver tests, read-only collision report |
| WP-03 | Revisioned claim schema/API, validation and state machine | reimbursement model/schemas/service/router, audit service | WP-02; D-04 zero and D-10 rounding decisions | transition/API tests and audit atomicity |
| WP-04 | Historical employment ownership and approver resolution | employment-history repository, company/reporting resolvers, reimbursement auth contexts | WP-01; D-03 & Manager policy | transfer/former employee and team-scope tests |
| WP-05 | Payroll cycle eligibility and review exceptions | PayrollSettings, cycle/run services, PayrollInputBuilder, Payroll Control | WP-03/04; Accounts cutoff confirmed | all eligibility/period/no-cycle tests |
| WP-06 | Atomic consumption, recalculation and finalization lock | payroll processor/run service/routes, reimbursement repository | WP-05; real replica set | concurrency/fault-injection tests; finalization race proof |
| WP-07 | Amount lineage, payslip/report/export reconciliation | payroll line item/payslip/report builders and serializers | WP-03/06; D-10 rounding confirmed | exact amount reconciliation tests |
| WP-08 | Frontend contract and browser workflow | reimbursement API, ESS, Manager, Accounts, Payroll Control, payslip pages | WP-01..07; D-11 route decision | typecheck/build plus authenticated browser/API flows |
| WP-09 | V1/V2 compatibility and integration regression | all registered legacy route/service/schema callers | WP-02..08 | endpoint matrix parity and full integration evidence |
| WP-10 | Migration rehearsal, rollback and signoff | migration/index proposal only, runbooks and audit docs | WP-09 | isolated rehearsal, duplicate inventory, owner signoff |

## 8. Database/migration constraints

No production/source database migration is in this plan. First perform read-only inventory in isolated snapshot/test DB: claim ID collisions, missing/malformed approved amounts, status variants, missing employee/company history, duplicate payroll inclusion, current index definitions, and legacy field shape. Any eventual migration must be additive and idempotent, with dry-run counts, backup/snapshot, batch bounds, before/after reconciliation, resume token and rollback plan. Never automatically infer `approvedAmount`; never rewrite `claimId` or audit references. Unique index proposals follow collision resolution only. Exercise migration and rollback solely in disposable isolated databases.

## 9. Rollback and release controls

Feature changes deploy behind a reversible server-side flag if the existing config supports flags; do not add infrastructure. If no supported flag exists, use a coordinated deployment/rollback plan rather than inventing a runtime dependency. Rollback disables new writes first; keep appended audit and prior payroll snapshots; do not delete financial history. Reconcile any partially processed isolated run before resuming. Source DB stays read-only until separately authorized and outside this planning task. Release requires finance/HR/security/application/database owners, full backend suite, focused replica-set tests, frontend typecheck/build and explicit acceptance of any gap in doc 22.

