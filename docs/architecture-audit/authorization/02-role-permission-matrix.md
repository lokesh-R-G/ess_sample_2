# 02 - Role and Permission Matrix

## 1. Discovered Roles
From [`backend/app/role/engine/seed_roles.py`](file:///c:/ess/ess_sample_2/backend/app/role/engine/seed_roles.py#L11-L19), the seeded roles are:

| `roleId` | Display Name | Default Base Scope | Notes |
| :--- | :--- | :--- | :--- |
| `employee` | Employee | `SELF` | Receives all canonical permissions with `SELF` scope. |
| `manager` | Manager | `TEAM` | Receives `SELF, TEAM` for attendance/leave/reimbursement/employee/salary-read; `COMPANY` for `organization.read`; `TEAM` for others. |
| `hr` | HR | `GLOBAL` | Receives all canonical permissions with `GLOBAL` scope. |
| `admin` | Admin | `GLOBAL` | Receives all canonical permissions with `GLOBAL` scope. |
| `accounts` | Accounts | `COMPANY` | Restricted to `attendance`, `reimbursement`, `payroll` modules minus `ACCOUNTS_EXCLUDED_PERMISSIONS`. |
| `accounts_md` | Accounts MD | `GLOBAL` | Receives all canonical permissions with `GLOBAL` scope. |
| `super_admin` | Super Admin | `GLOBAL` | Receives all canonical permissions with `GLOBAL` scope. |
| **`md`** | **MD** | **MISSING** | **Not defined in `seed_roles.py`!** |

## 2. Critical Findings on Role & Permission Model
1. **Missing `md` Role**: The `MD` role required by the business (for Organization Management, Salary Configuration, CTC Revision Calculator) is **not** seeded in `ROLES` in `seed_roles.py`.
2. **Over-Privileged `hr`, `admin`, `accounts_md`, `super_admin`**: All four roles are seeded with **every** canonical permission at `GLOBAL` scope. There is no distinction between read-only, approval, and configuration permissions for `accounts_md` vs `admin` vs `super_admin`.
3. **Employee Seeded with All Permissions at `SELF` Scope**: `seed_roles.py` grants `employee` every permission (including `organization.manage`, `payroll.salary.manage`, `scheduler.configure`) at `SELF` scope. While `SELF` fails when `resource_context` is `{}` (no `empId`), any endpoint that passes `self_context` or `empId` could inadvertently allow an employee to pass a permission check.
4. **No User-Specific Permission Overrides**: `authorize()` in [`backend/app/rbac/engine.py`](file:///c:/ess/ess_sample_2/backend/app/rbac/engine.py#L43-L129) only reads `db.role_permissions` by `roleId`. There is no support for per-user permission overrides.
