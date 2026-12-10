# RBAC and Queue Authorization Plan

**Related findings:** DEF-001; suspected Manager queue context issue.  
**Status:** design proposed, no code changed.

## Architecture

Do not attach a fake claim resource to a collection endpoint or grant GLOBAL. Collection authorization must prove the caller has the exact permission and the requested collection is constrained by a scope derived from trusted identity/employment data. Individual resource authorization separately resolves the canonical claim and checks its current employee/company/manager context. The final database query must repeat the same company/team/employee filter; authorization does not replace query filtering.

Reuse `require_permission`, live `role_permissions`, `authorize`, `get_current_user`, and authoritative `employee_employment_histories` resolution. Preferred narrow addition is a collection-scope dependency/helper that: (1) loads exact permission mapping; (2) resolves actor's current employment using permanent `employeeId` and `isCurrent:true, deletedAt:null`; (3) verifies scope using actor context; (4) returns immutable resolved filter context; (5) fails closed for missing/ambiguous company/manager. Use current company as an authorized scope only if authoritative assignment confirms it; never trust query/body companyId.

For Manager list: require `reimbursement.approve`; derive actor employeeId and current reporting relationships; query claim employeeIds from current employment-history rows whose managerId is actor's permanent employeeId; filter claims to those IDs and allowed queue states. Do not use arbitrary client managerId or companyId. For Accounts list: require `reimbursement.manage`; derive assigned company from authenticated current organization/role assignment; query that company across branches. If multiple-company assignments exist in actual data, resolve the full permission assignment set rather than infer from first record. Empty/failed resolution returns 403/empty only according to approved semantics, never GLOBAL.

## Endpoint authorization matrix

| Endpoint | Permission | Role(s) from approved mappings | Scope | Trusted context | Query filter | Missing context | Cross-scope behavior |
|---|---|---|---|---|---|---|---|
| `POST /trip-sheet` | reimbursement.create | Employee and any explicitly mapped create role | SELF | current user permanent employeeId + current employment company/branch | insert employeeId from principal; disregard client IDs | deny if no current employment | cannot submit for another employee |
| `GET /my-claims` | reimbursement.read | Employee; other roles only if mapped | SELF | principal employeeId | `employeeId == principal.employeeId` | deny | no caller-supplied employee filter |
| `GET /approvals/pending` | reimbursement.approve | Manager, plus any separately mapped global approver | TEAM / GLOBAL | Manager principal + authoritative current subordinate histories; GLOBAL uses explicit permission mapping | employeeId `$in` current managed employee set; company derived from histories if policy requires | deny list / empty only if actor has no reports; distinguish no reports from failure | other manager team never selected |
| `POST /approvals/{claimId}/action` | reimbursement.approve | Manager or mapped global role | TEAM/GLOBAL | canonical claim resolved by claimId; employee current history; actor principal | conditional update includes claim identity, status, and team relation checked | 404 for unknown; 403 for out-of-team | 403; no mutation/audit |
| `GET /accounts/pending` | reimbursement.manage | Accounts, Accounts MD/Admin/HR only if mapped | COMPANY/GLOBAL per mapping | company assignment/current employment or explicitly assigned organization scope | companyId `$in` trusted set; all company branches | deny and do not query unscoped | other company never returned |
| `POST /accounts/{claimId}/action` | reimbursement.manage | same approved roles | COMPANY/GLOBAL | canonical claim's company + actor's trusted company assignments | claim company predicate repeated in conditional write | 404 unknown; 403 if unresolved/outside | no claim/audit change |
| `PATCH /claims/{claimId}/accounts-modify` | reimbursement.manage | same | COMPANY/GLOBAL | same as Accounts action | state and company predicates on conditional update | deny | no write |
| Payroll reimbursement reads | existing payroll permission | payroll roles per current mapping | COMPANY/GLOBAL | authenticated payroll company context/cycle | company + employee IDs + cycle | deny | no other-company amounts or personal salary data |

Actual `role_permissions` is the source of permissions; don't infer action rights from role names. Existing seeds include Accounts COMPANY read/manage and Manager TEAM approve; HR/Admin mappings do not automatically permit approve. Role-level combinations must be read/covered in tests. `authorize` has special terminated-user handling; list actions remain denied if permission not read. Historical self view must be a read permission and only own employeeId.

## Files

- **MODIFY:** `backend/app/reimbursement/routes/router.py` collection route dependencies and claim context; use route-level context for resource actions.
- **REUSE:** `backend/app/dependencies.py`, `backend/app/rbac/engine.py`, `backend/app/rbac/context_providers.py`, employment-history repository/service; avoid broad rewrite.
- **MODIFY only if needed:** RBAC engine with a narrowly scoped collection authorization helper, preserving existing `authorize` semantics for all other modules.
- **NO CHANGE:** permission catalog/role scope grants unless current seed is proven incorrect; no new role or GLOBAL grant.

## Acceptance

API tests demonstrate permission and filter independently: company A Accounts sees both A branches only, cross-company/mutated IDs get 403/404; Manager sees managed current employee claims only; missing context fails closed; terminated Employee can GET own history only and cannot create/action; employee URL/payload tampering cannot expose peer claims; salary fields never appear in reimbursement responses.
