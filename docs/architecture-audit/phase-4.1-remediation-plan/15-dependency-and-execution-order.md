# Dependency and Execution Order

## Dependency graph

```mermaid
flowchart TD
  A[ A: Python and frontend execution recovery ] --> B[ B: RBAC collection and resource scope ]
  A --> C[ C: strict action validation ]
  B --> F[ F: canonical state transitions ]
  C --> F
  K[ K: claim identity inventory and resolver ] --> F
  K --> G[ G: atomic state plus audit ]
  D[ D: financial data contract and policy decisions ] --> E[ E: payroll approved amount ]
  D --> F
  D --> H[ H: payroll period and company eligibility ]
  F --> G
  G --> E
  G --> I[ I: idempotent payroll assignment/settlement ]
  H --> I
  E --> I
  I --> J[ J: finalized payroll protection ]
  D --> L[ L: frontend/API contract ]
  B --> L
  C --> L
  F --> L
  E --> L
  G --> M[ M: integration, concurrency and regression tests ]
  I --> M
  J --> M
  K --> M
  L --> M
```

## Recommended sequence

1. **A** recover runtime and build diagnosis; establish isolated replica-set test environment without touching configured backup DB.
2. **K-inventory** canonical identity/collision read-only report (identity must be stable before CAS and settlement uniqueness). No writes yet.
3. **B + C** collection/resource scopes and strict actions; keep permission names and valid payloads unchanged.
4. **D + H decisions** agree financial fields, late-period/cutoff, transfer assignment, historical missing amount, amount modifications and inclusion-vs-settlement.
5. **D implementation + F** make proposals/reapproval/final approval and status guards consistent; implement transition and reason validation together.
6. **G** transactionally couple transition and audit; this must ship with F or there is an intermediate inconsistent state.
7. **H + E** period/company selector and approved amount consumer together; do not switch builder alone while old records have missing approvedAmount.
8. **I + J** transactional claim assignment with payroll version/line persistence and finalized-state checks. These must be designed together to avoid duplicate inclusion or historical mutation.
9. **K compatibility writes/index** deploy canonical write/dual-read, inventory conflicts, then index only after cleanup approval.
10. **L** frontend contract/UI after API contract frozen; client changes can be coordinated in the same release behind backward-compatible response fields.
11. **M** focused to full regression, browser and isolated concurrency/fault tests; independently audit evidence and decide Phase 4 closure.

## Final approved-decision alignment

The sequence above is subordinate to approved decisions D-01..D-11 in `19-approved-business-decisions.md`. Resolve implementation prerequisites before dependent code: Accounts cutoff mapping (WP-05); expense-date company support for former/transferred employees (WP-04/WP-05); explicit-zero validity and rounding mode (WP-03/WP-07); payment-confirmation evidence (settlement); and complete attachment route inventory (WP-01/WP-08). Do not block independent read-only inventory and environment diagnosis on these decisions. Do not treat this plan as implementation authorization. The definitive work-package dependencies and readiness verdict are in docs 20 and 22.

## Parallelizable work

Environment diagnosis, read-only identifier/legacy data schema inventory, permission map inventory, frontend caller inventory, and test-case fixture design can run in parallel. Code changes to transitions/audit/amount must not be split across releases without a temporary compatibility strategy. Period/cutoff and approvedAmount migrations cannot be finalized until finance decisions. No Phase 5 work is in this plan.
