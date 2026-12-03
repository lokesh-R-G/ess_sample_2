# 06 - Security Findings and Remediation Plan

## 1. Ranked Security Findings

### Critical
1. **Unauthenticated Payroll Endpoints**: `payroll_ledger_routes.py`, `payroll_summary_routes.py`, and `salary_preview_routes.py` have no `get_current_user` or `require_permission` dependencies.
2. **Unprotected Salary & CTC Revision APIs**: All 13 route files in `backend/app/salary/routes/` (including `employee_salary_revision_routes.py`, `employee_salary_routes.py`, `salary_structure_routes.py`) only check `get_current_user`, allowing any authenticated employee to read/modify salary structures and revisions.
3. **Unprotected Organization Management APIs**: `company_routes.py`, `department_routes.py`, `designation_routes.py`, `organization_routes.py`, and `POST/PUT/DELETE` in `branch_routes.py` only check `get_current_user`.
4. **Unprotected Employee Sub-Resource APIs**: 19 route files in `backend/app/employee/routes/` (including `employee_role_assignment_routes.py`, `employee_bank_routes.py`, `employee_payroll_config_routes.py`) lack `require_permission`.

### High
5. **Missing `md` Role**: `md` is not seeded in `backend/app/role/engine/seed_roles.py`.
6. **Over-Privileged Global Roles**: `hr`, `admin`, `accounts_md`, and `super_admin` all receive `GLOBAL` scope on every canonical permission.
7. **No Employment Termination Check in `get_current_user`**: Terminated employees whose `users.isActive` is still `True` retain full API access.
8. **No Token Revocation / Logout Invalidation**: JWTs cannot be invalidated on logout or role/password change.

### Medium
9. **Frontend `AuthContext` Stale Fallback**: `AuthContext.tsx` falls back to `localStorage` `getStoredUser()` if `/auth/me/` fails.
10. **Employee Seeded with All Permissions at `SELF` Scope**: `seed_roles.py` grants `employee` all permissions at `SELF` scope instead of only employee-appropriate permissions.

## 2. Prioritized Remediation Plan
1. **Phase 1 (Immediate)**: Add `get_current_user` + `require_permission` to all unauthenticated/unprotected routes in `payroll/routes/`, `salary/routes/`, `organization/routes/`, and `employee/routes/`.
2. **Phase 2 (Role & Scope Alignment)**: Define and seed the `md` role; restrict `accounts_md`, `hr`, `admin`, and `employee` permissions in `seed_roles.py` to match the approved matrix.
3. **Phase 3 (Session & Identity Hardening)**: Add employment status check in `get_current_user`, implement token revocation/versioning, and remove the `localStorage` fallback on `/auth/me/` failure in `AuthContext.tsx`.
4. **Phase 4 (Regression Testing)**: Add automated pytest tests covering all 15 scenarios in Section 12 of the audit requirements.
