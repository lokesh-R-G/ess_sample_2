# Identifier Consistency Plan

**Canonical business identity proposed:** `claimId` (UUID string). Mongo `_id` remains storage identity. Employee identity remains permanent `employeeId`; employeeCode/empId are aliases and must resolve through authoritative current/history records.

## Current path

Creation writes same UUID to claim `id` and `claimId`; embedded tripSheet also stores claimId. UI keys rows by `id`, sends that value as action path ID. Most service queries use `$or: [{id}, {claimId}]`; RBAC `claim_context` looks only at claimId. Payroll line items use `reimb_<Mongo _id>` and payroll snapshot stores `_id` list, not business claimId. The `$or` query can match different records if legacy data conflicts. `init_indexes` shows generic company/employee/createdAt indexes for reimbursement claims but no claimId unique index.

## Plan

- **MODIFY:** create/repository/service to guarantee claimId generated once and preserved, and return API `id` as a compatibility alias equal to claimId. Never expose Mongo `_id` as employee-facing identity.
- **MODIFY:** central claim resolver accepts claimId and reads a normalized query; if both legacy `id` and `claimId` can match different documents, fail closed with a data-integrity error and log a non-secret operational diagnostic. Do not use arbitrary first-match behavior.
- **MODIFY:** payroll line item/snapshot include claimId alongside internal Mongo reference; API continues accepting existing path identifier during compatibility window.
- **READ-ONLY inventory:** count missing/duplicate/conflicting ids, claimId fields, employeeId current histories, payroll line references and audit references; produce deterministic collision report before any unique index or data correction.
- **INDEX candidate:** unique sparse/partial index on canonical claimId after cleanup/compatibility plan, plus queue indexes. Existing duplicate records are never auto-deleted or assigned regenerated identifiers.
- **NO CHANGE:** employee historical records are not separate employee identities; resolve permanent employeeId and current history where operationally needed. Do not mutate historical employer records.

## Migration/rollback

No bulk migration in initial code release. Deploy tolerant dual-read, canonical writes, metrics; inventory; manually resolve individual conflicts with owner signoff; then create unique index. Rollback code can retain dual-read, but cannot drop a new index until writer/duplicate analysis and approval. See migration plan.
