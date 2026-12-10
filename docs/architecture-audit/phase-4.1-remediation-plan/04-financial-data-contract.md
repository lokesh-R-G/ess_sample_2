# Reimbursement Financial Data Contract

**Status:** proposed contract; finance choices remain in decision register. No migration implied.

## Inventory observed in source

| Current field | Current location/use | Finding |
|---|---|---|
| `claimedDistance` | trip request and embedded `tripSheet` | employee-entered distance claim; backend also derives odometer distance |
| `calculatedDistance` | embedded tripSheet | derived as endOdometer-startOdometer |
| `ratePerKm` | embedded tripSheet from company/effective policy | calculation input snapshot |
| `calculatedAmount` | claim and tripSheet | created as calculatedDistance × policy rate; payroll currently consumes this |
| `claimedAmount` | CashVoucherRequest/model | legacy request concept; current Phase 4 trip route does not create this type |
| `amount` | Accounts modification payload/route | top-level ad hoc value; source of approvedAmount if truthy |
| `distanceKm` | Accounts modification payload/route/UI | top-level ad hoc field, not embedded tripSheet.calculatedDistance |
| `approvedAmount` | claim model and Accounts final approval | final actor-approved amount, but downstream payroll ignores it |
| `reimbursementAmount` | Payroll document | payroll-level aggregate consumed by payslip data builder/export |
| `reimbursementsTotal` | payroll input/snapshot | total passed to calculation/payslip |
| `settledAmount` | no occurrence found in scanned reimbursement/payroll source | not an established field; do not assume it exists |

Other models: `CashVoucherModel` includes `claimedAmount` and `calculatedAmount`; legacy reimbursement repositories/models use separate collections. The V2 trip flow writes `reimbursement_claims` and embedded `tripSheet`; no active cash-voucher route was found in the audited router. Read-only full schema inventory must precede any migration.

## Proposed canonical semantics

| Field | Business meaning | Authoritative producer | Permitted writers | Consumers | Validation |
|---|---|---|---|---|---|
| `submission` snapshot / existing request fields | immutable employee-originating inputs (odometer, claimedDistance, dates, receipt data; claimedAmount only for applicable type) | Employee submission service | create only | UI, audit, calculation | schema/type, nonnegative, trip date, odometer rules |
| `calculatedAmount` | system calculation under identified policy/version from retained inputs | reimbursement calculator/service | create and controlled recalculation before approval; do not overwrite original snapshot | Manager/Accounts review display; diagnostic only after final approval | finite, currency precision, input/policy version captured |
| calculation input snapshot | effective distance/rate/category/policy version | calculation service | create; Accounts change through controlled modification workflow | audit, recomputation, display | recompute amount whenever calculation input changes |
| `accountsModifiedAmount` (proposed optional) | Accounts proposed override before final manager reapproval/final Accounts action | Accounts modification endpoint | Accounts only, before payroll reservation | Manager/Accounts UI and audit | reason mandatory, >=0, bounded currency precision |
| `approvedAmount` | final authoritative amount after Accounts final approval | Accounts final approval service | service only, once per approved state; revised only via full reapproval or correction workflow | payroll builder/processor, payslips/reports | required, finite, nonnegative; exact currency rounding policy |
| `payrollCycleId` + settlement/reservation metadata (proposed reuse/extension) | claim's one payroll-cycle assignment and lifecycle linkage | atomic payroll claim consumer | payroll service only | payroll, audit/reconciliation | unique one claim-to-one active/final settlement; idempotency key |
| Payroll line amount | amount included in this payroll version | processor from approvedAmount snapshot | payroll processor only | payslip/export/report | equals snapshot amount; line item references canonical claimId |

Prefer preserving existing inputs and adding the smallest necessary metadata. A distinct immutable `submission` subdocument and immutable modification history are technically clean but would require response migration; alternatively keep existing top-level/nested originals read-only and use append-only audit events as source for successive changes. Choose only after examining stored documents and all callers. Do not overwrite `calculatedAmount` to represent Accounts' amount.

## Modification/recalculation contract

If Accounts changes distance/odometer/category inputs, update a *proposed working input snapshot*, re-run the existing mileage/policy calculation path using the original applicable policy version, and expose the revised calculation to Manager. Do not keep stale calculatedAmount. If Accounts directly modifies amount, record a separate proposed override and reason; `approvedAmount` remains unset/unchanged until Manager reapproval then Accounts final review. Whether amount override and distance edit may coexist, and whether overridden amount can differ from policy calculation, requires finance approval (D-08). Preserve pre-modification values in append-only event; no in-place destruction of submitted values.

## Legacy claims without valid approved amount

Do **not** fall back to `calculatedAmount`. A read-only inventory must count eligible claims by company/status, presence/type/finite range of approvedAmount, payrollCycleId, payroll record/line item, and current/previous payroll state. Options: (A) quarantine/exclude from future payroll pending authorized manual review; (B) reconstruct approval from immutable audit and verify against payroll snapshot, then individually remediate with Finance signoff; (C) one-time audited backfill only if approved evidence proves exact amount. Financial risk: A delays payment; B/C risk silently changing historical amounts. No automatic migration without per-record evidence and approved policy.
