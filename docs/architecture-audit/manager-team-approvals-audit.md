# Manager Team Approvals Audit

## 1. Why the Manager Approvals Page Was Previously Hidden
1. **Backend Role Matrix (`backend/app/role/engine/seed_roles.py`)**: `ROLE_PERMISSION_MATRIX["manager"]` only included `leave.read` and `reimbursement.read` (`["SELF", "TEAM"]`), and **omitted `leave.approve` and `reimbursement.approve`**.
2. **Frontend Sidebar (`src/components/layout/Sidebar.tsx`)**:
   - `Leave Approvals` (`/admin/approvals`) required `leave.approve`.
   - `Reimbursement Review` (`/admin/reimbursement-approvals`) required `reimbursement.manage` (an Accounts/policy permission) instead of `['reimbursement.approve', 'reimbursement.manage']`.

## 2. Existing Approval Workflows
- **Leave Approval**:
  - `GET /api/leave/pending/` (`backend/app/api/routes/leave.py`) previously returned all pending leave requests without team scoping.
  - `POST /api/leave/{req_id}/approve/` and `POST /api/leave/{req_id}/reject/` previously lacked `resource_context_provider` for `TEAM` scope enforcement.
  - V2 Approval Inbox (`backend/app/approval/routes/router.py`) already scopes `GET /inbox/manager/me` and `GET /inbox/manager/{manager_employee_id}` using `get_reporting_employee_ids`.
- **Reimbursement Approval**:
  - `GET /api/reimbursement/approvals/pending` and `POST /api/reimbursement/approvals/{claim_id}/action` (`backend/app/reimbursement/routes/router.py`) handle Manager/HOD-stage review with `reimbursement.approve` and `claim_context`.
  - `GET /api/reimbursement/accounts/pending`, `POST /api/reimbursement/accounts/{claim_id}/action`, and `PATCH /api/reimbursement/claims/{claim_id}/accounts-modify` handle Accounts-stage review.

## 3. Permission IDs Added or Modified
- **`backend/app/role/engine/seed_roles.py`** (`ROLE_PERMISSION_MATRIX["manager"]`):
  - Added `"leave.approve": ["TEAM"]`
  - Added `"reimbursement.approve": ["TEAM"]`
- No new permission IDs were invented; both already existed in `CANONICAL_PERMISSIONS` (`backend/app/permission/engine/seed_permissions.py`).
- Manager still does **not** have `reimbursement.manage`, `attendance.manage`, `attendance.sync`, `employee.manage`, `payroll.calculate`, or `organization.manage`.

## 4. Backend Authorization Changes
- **`backend/app/api/routes/leave.py`**:
  - Added `leave_request_context` provider resolving `empId` and `companyId` from `db.leave_requests` + `db.employees` (`isCurrent: True`).
  - Scoped `GET /pending/` for non-admin/non-HR callers using `get_reporting_employee_ids(db, manager_emp_id, include_self=False)`.
  - Attached `resource_context_provider=leave_request_context` to `POST /{req_id}/approve/` and `POST /{req_id}/reject/`.
- **`backend/app/reimbursement/routes/router.py`**:
  - Changed `GET /accounts/pending` and `POST /accounts/{claim_id}/action` from `reimbursement.approve` to `reimbursement.manage` so Managers with `TEAM`-scoped `reimbursement.approve` cannot access Accounts-stage endpoints.

## 5. Frontend Navigation and Route Changes
- **`src/components/layout/Sidebar.tsx`**:
  - Added `requiredPermissions?: string[]` support to `NavItem` filtering.
  - Updated `/admin/reimbursement-approvals` to `requiredPermissions: ['reimbursement.approve', 'reimbursement.manage']`.
- **`src/App.tsx`**:
  - Already guarded `/admin/leave-approvals` with `['leave.approve']` and `/admin/reimbursement-approvals` with `['reimbursement.approve', 'reimbursement.manage']`.
- **`src/pages/admin/AdminReimbursementApprovals.tsx`**:
  - Already gates `Accounts Review` modifications behind `hasPermission('reimbursement.manage')` and defaults Managers to the `HOD` tab when `hasPermission('reimbursement.approve')` is true.

## 6. Tests Executed and Results
- **Command**: `python -m pytest app/tests/test_manager_team_approvals.py app/tests/test_manager_data_access.py -v`
- **Result**: **10 passed** (`VERIFIED`)
  - `test_1_to_4_manager_role_has_team_scoped_approvals_only` — PASSED
  - `test_5_6_manager_cannot_approve_other_team_or_company` — PASSED
  - `test_7_employee_cannot_approve_own_request` — PASSED
  - `test_8_accounts_retains_company_reimbursement_permissions` — PASSED
  - `test_9_hr_and_admin_boundaries_preserved` — PASSED
  - `test_10_super_admin_retains_global_access` — PASSED
  - `test_11_12_manager_cannot_modify_accounts_claims_or_attendance` — PASSED
  - `test_reporting_hierarchy_service`, `test_approval_repository_scoped_query`, `test_approval_service_scoping` — PASSED

## 7. Status Summary
| Area | Status | Notes |
| :--- | :--- | :--- |
| Manager Role Permissions (`seed_roles.py`) | **VERIFIED** | `leave.approve` and `reimbursement.approve` scoped to `["TEAM"]`. |
| Backend Team-Level Authorization | **VERIFIED** | `leave.py` and `reimbursement/routes/router.py` enforce `TEAM` scope and separate Accounts endpoints. |
| Frontend Sidebar & Route Guards | **VERIFIED** | `Sidebar.tsx` and `App.tsx` use effective permissions. |
| Automated Regression Tests | **VERIFIED** | 10/10 passed in `pytest`. |
| Live Staging UI Walkthrough | **IMPLEMENTED BUT NOT TESTED** | Live browser login with a staging Manager account was not executed in this session; seed script (`seed_roles_and_mappings`) should be run in staging if DB role mappings are persisted. |
