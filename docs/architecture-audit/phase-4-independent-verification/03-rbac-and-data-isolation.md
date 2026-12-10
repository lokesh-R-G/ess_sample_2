# RBAC and Data Isolation

**Status:** PARTIALLY VERIFIED; mappings/source inspected, HTTP tests not executable.

| Endpoint (`/api/v2/reimbursement`) | Permission | Resource context | Assessment |
|---|---|---|---|
| `POST /trip-sheet` | `reimbursement.create` | current-user self | employeeId comes from current user, not payload |
| `GET /my-claims` | `reimbursement.read` | current-user self | service filters employeeId |
| `GET /approvals/pending` | `reimbursement.approve` | none | TEAM permission receives `{}`; engine needs target for TEAM |
| `POST /approvals/{claim_id}/action` | `reimbursement.approve` | claim lookup by claimId | service checks current employment-history managerId |
| `GET /accounts/pending` | `reimbursement.manage` | none | COMPANY-only Accounts permission fails without companyId context (DEF-001) |
| `POST /accounts/{claim_id}/action` | `reimbursement.manage` | claim lookup by claimId | company check depends on route dependency; service checks status only |
| `PATCH /claims/{claim_id}/accounts-modify` | `reimbursement.manage` | claim lookup by claimId | same scope dependency; no state guard |

`main.py:166` registers the router under `/api/v2/reimbursement`. `require_permission` (`dependencies.py:117-140`) documents that omitted resource context permits only GLOBAL scope. `rbac/engine.py` requires matching companyId for COMPANY and resolves current histories for TEAM. Role mapping tests verify mappings, not HTTP execution. Accounts queue is a confirmed access defect. Employee SELF, Manager cross-team, Accounts company/branch, terminated historical access, and HR/Admin/Accounts MD/Super Admin endpoint permissions remain unverified at the HTTP boundary. Two-company/two-branch dataset was not executed. No evidence here establishes unauthorized salary exposure; payroll integrations need dedicated response tests.
