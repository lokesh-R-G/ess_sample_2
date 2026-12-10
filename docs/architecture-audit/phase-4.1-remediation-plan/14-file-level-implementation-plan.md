# File-Level Implementation Plan

Classification is proposed; final files may change after owner approval and test discovery. No file is changed by this plan.

| WP | Defect | Priority | Path / class or function | Classification | Proposed responsibility / schema/API/UI/index/transaction impact | Dependency / compatibility / migration / rollback | Tests / acceptance / complexity |
|---|---|---|---|---|---|---|---|
| ENV | — | P0 | `.venv`, `backend/.venv` (recreate only after interpreter recovered) | MODIFY runtime only with approval | point to valid Python; exact requirements, no version drift | preserve old env; no app contract; restore old config if needed | focused pytest runs; Low/Med |
| RBAC | DEF-001 | P0 | `backend/app/reimbursement/routes/router.py`: queue routes, `claim_context` | MODIFY | trusted collection context; resource context; same route wire format | reuse RBAC; fail closed; no migration/index | role/company/team API matrix; Med |
| RBAC | DEF-001 | P1 conditional | `backend/app/rbac/engine.py`, `dependencies.py`, `context_providers.py` | REUSE; MODIFY narrowly only if necessary | collection scope check separate from resource check | no role changes; broad regressions required | existing RBAC suite + collection cases; High if engine modified |
| ACT | DEF-006 | P1 | `router.py`: ActionReq; `reimbursement_service.py`: action entry points | MODIFY | enum/Literal and defensive exact action; valid wire strings unchanged | no migration; V1/V2 caller inventory | malformed/action state no-write tests; Low |
| FIN | DEF-002 | P0 | reimbursement schemas/models, service modification/approval | MODIFY | define immutable inputs/proposed mod/final approved field; retain current fields where compatible | finance decision; legacy no-fallback; additive schema | amount lineage/calculation tests; High |
| FIN | DEF-002 | P0 | `payroll_input_builder.py`: `build` | MODIFY | select authorized cycle/company claims; sum approvedAmount; invalid legacy surfaced | depends on period decision and data contract | builder tests; MED |
| FIN | DEF-002 | P0 | `payroll_processor.py`: `_calculate_core`, `process_employee` | MODIFY | line/snapshot/aggregate same approved amount and identity | transactional settlement package | payroll/paystub/export invariants; High |
| FIN | DEF-002 | P1 | `payslip_data_builder.py`, `payroll_export_service.py`, `admin_payroll_routes.py` | MODIFY only where audit confirms independent mapping | same stored approved aggregate; scoped response | preserve output shape/additive fields | payslip/export reconciliation; Med |
| STATE | DEF-003/005 | P0 | reimbursement service transitions | MODIFY | central transition table; expected-state CAS; status guard | transaction topology; preserve current status vocabulary | stale requests, role transition matrix; High |
| AUD | DEF-003 | P0 | reimbursement service/router; `reimbursement_audit_logs` writer | MODIFY | transition + append event in one transaction; original/proposed/approved amounts; actor/correlation | replica set; possible additive audit schema | fault-injection + concurrency; High |
| PERIOD | DEF-004 | P0 | payroll input builder; reimbursement service approval timestamp | MODIFY | implement chosen expense/approval/cutoff and company ownership rule | D-01..03 required; legacy dates inventory | date/transfer/cutoff cases; High |
| IDEM | DEF-004 | P0 | `payroll_processor.py`, payroll run service/repositories | MODIFY | per-claim conditional assignment, cycle key, transactional retries/draft versioning | D-07; replica set | concurrent/fault retry; High |
| FINAL | DEF-005 | P0 | `router.py` modification/action; payroll recalc routes/service; payslip service if needed | MODIFY | deny claim mutation after reserved/finalized point; recalc state guard | D-06/D-07; no correction policy invented | finalized snapshot immutability; High |
| ID | suspected | P1 | reimbursement repositories/service/router; payroll line item schema | MODIFY | canonical claimId, ambiguity detection, API id alias, line linkage | collision inventory before unique index | conflict-ID and old-client tests; Med |
| IDX | ID/PER/IDEM | P1 | `backend/app/db/mongo.py` | MODIFY only after evidence | claimId uniqueness/queue indexes, query plans | read-only duplicate report, controlled rollout, rollback | index migration rehearsal; Med |
| UI | FIN/STATE/RBAC | P1 | `src/services/reimbursement.api.ts`, employee/admin pages | MODIFY | approved vs calculated display, valid actions, 409 refresh, fields | backend contract first; preserve paths | typecheck/browser; Med |
| UI | FIN | P1 | payroll control/tab, payslip UI | MODIFY | labels and amount consistency, no duplicated total | contract first | browser/reconciliation; Med |
| ATTACH | separate | P2/decision | route inventory and existing attachment service/repository | REUSE or CREATE only if confirmed absent | implement authenticated upload/download under existing storage | verify alternate route first; separate scope; storage constraints | API/browser access tests; Med |
| TEST | all | P0 | `backend/app/tests/`, `backend/app/tests/integration/ess_hrms/` | CREATE/MODIFY | scenario fixtures, actual service/API and isolated DB | no source DB; keep baseline failures separate | matrix in 13; High |

## No-change/deprecation rule

`backend/app/reimbursement/routes/trip_sheet_claim_routes.py`, `cash_voucher_claim_routes.py`, legacy models/repositories and V1 surfaces remain NO CHANGE unless route inventory proves an actual caller requires a compatibility adapter. Do not DEPRECATE or delete files based only on directory names. `backend/app/tests/test_phase4_reimbursement_workflow.py` must not be weakened; extend it or add focused integration tests after runtime recovery.
