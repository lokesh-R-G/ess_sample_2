# 04 - Backend API Authorization Audit

## 1. Summary of Backend Route Protection
A repository-wide scan of FastAPI route files revealed widespread missing `require_permission` guards and several completely unauthenticated route files.

## 2. Critical Unauthenticated / Unprotected Routers

### 2.1 Completely Unauthenticated (No `get_current_user`, No `require_permission`)
- [`backend/app/payroll/routes/payroll_ledger_routes.py`](file:///c:/ess/ess_sample_2/backend/app/payroll/routes/payroll_ledger_routes.py)
- [`backend/app/payroll/routes/payroll_summary_routes.py`](file:///c:/ess/ess_sample_2/backend/app/payroll/routes/payroll_summary_routes.py)
- [`backend/app/payroll/routes/salary_preview_routes.py`](file:///c:/ess/ess_sample_2/backend/app/payroll/routes/salary_preview_routes.py)

### 2.2 Authenticated Only (`get_current_user`, Missing `require_permission`)
Any logged-in `Employee` can call these endpoints directly:
- **Organization Management**:
  - `company_routes.py` (CRUD companies)
  - `branch_routes.py` (`POST /`, `GET /{id}`, `PUT /{id}`, `DELETE /{id}` — only `GET /` has `require_permission`)
  - `department_routes.py`, `designation_routes.py`, `shift_routes.py`, `role_routes.py`, `organization_routes.py`, `essl_machine_routes.py`
- **Salary Configuration & CTC Revisions**:
  - All 13 route files in `backend/app/salary/routes/` (`employee_salary_routes.py`, `employee_salary_revision_routes.py`, `salary_structure_routes.py`, `salary_component_routes.py`, `salary_grade_routes.py`, `salary_policy_routes.py`, `salary_rule_routes.py`, `pay_group_routes.py`, `cost_center_routes.py`, etc.)
- **Employee Sub-Resources**:
  - 19 route files in `backend/app/employee/routes/` (e.g., `employee_bank_routes.py`, `employee_payroll_config_routes.py`, `employee_role_assignment_routes.py`, `employee_exit_routes.py`, `employment_history_routes.py`) lack `require_permission`.
- **Legacy / V2 APIs**:
  - `backend/app/api/routes/leave_policy_v2.py`, `leave_v2.py`, `miss_punch.py`, `payslip.py`, `policy.py`, `profile_v2.py`, `workflow.py` lack `require_permission`.
