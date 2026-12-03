# 05 - Global and Organizational Scope

## 1. Scope Evaluation in RBAC Engine
In [`backend/app/rbac/engine.py`](file:///c:/ess/ess_sample_2/backend/app/rbac/engine.py#L70-L126), `authorize()` evaluates scopes in order:
- `SELF`: `rc.get("empId") == user.get("empId")`
- `TEAM`: Resolves target `employeeId` -> queries `db.employee_employment_histories` (`isCurrent=True, deletedAt=None`) -> checks `managerId in (user.get("employeeId"), user.get("empId"))`. Fails closed if no active history exists.
- `BRANCH`: `rc.get("branchId") and rc.get("branchId") == user.get("branchId")`
- `COMPANY`: `rc.get("companyId") and rc.get("companyId") == user.get("companyId")`
- `GLOBAL`: Unconditional `return None` (grants access).

## 2. Scope Findings
1. **Global Roles (`super_admin`, `admin`, `accounts_md`, `hr`)**:
   - Currently all four are seeded with `GLOBAL` scope on **all** permissions. There is no separation between global visibility and module/action restrictions.
2. **MD Role**:
   - `md` is **not** defined in `seed_roles.py`. Its intended company scope and action permissions must be explicitly defined and seeded.
3. **Manager & Branch Scope**:
   - `TEAM` scope in `engine.py` is well-implemented and fails closed.
   - However, endpoints that do not use `require_permission` (e.g., `salary/*`, `organization/*`, `employee/*` sub-routes) bypass scope checks entirely, allowing managers or employees to access other companies/branches.
4. **Trusting Frontend `companyId`**:
   - [`query_company_context`](file:///c:/ess/ess_sample_2/backend/app/rbac/context_providers.py#L74-L76) uses `companyId` from query params if provided, otherwise `current_user.get("companyId")`. This is safe **only** when paired with `require_permission`, because `COMPANY` scope compares `rc["companyId"] == user["companyId"]`. Endpoints that accept `companyId` without `require_permission` trust the frontend blindly.
