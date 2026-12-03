# 03 - Admin Panel Access Audit

## 1. ESS Portal to Admin Panel Entry
- **Frontend Route Guard**: `/admin` in [`src/App.tsx`](file:///c:/ess/ess_sample_2/src/App.tsx#L148-L150) is wrapped in:
  ```tsx
  <ProtectedRoute requireAnyPermission={[
    'employee.read', 'leave.read', 'device.sync', 'payroll.read',
    'organization.manage', 'attendance.read', 'attendance.sync', 'scheduler.configure'
  ]}>
  ```
- **`hasPermission` Logic**: In [`src/context/AuthContext.tsx`](file:///c:/ess/ess_sample_2/src/context/AuthContext.tsx#L71-L77), `hasPermission(permissionId)` returns `false` if `scopes` is empty or `scopes` is `['SELF']` only. This correctly prevents standard `Employee` users (who only have `SELF` scopes) from entering `/admin` in the UI.
- **Direct URL Navigation**: `ProtectedRoute` ([`src/components/auth/ProtectedRoute.tsx`](file:///c:/ess/ess_sample_2/src/components/auth/ProtectedRoute.tsx#L18-L21)) redirects unauthorized users to `/access-restricted`.

## 2. Admin Panel Sidebar vs Route Protection
- Sidebar items in [`src/components/layout/Sidebar.tsx`](file:///c:/ess/ess_sample_2/src/components/layout/Sidebar.tsx#L49-L69) filter visibility by `requiredPermissions`.
- **Gap**: `AdminDashboard` (`/admin` index) is always visible in the sidebar if the user can enter `/admin`, even if they lack `organization.manage` or `organization.read` (which the `<Route index>` requires).

## 3. Restricted Administrative Pages (Frontend vs Backend)
| Page | Frontend Route & Guard | Backend Enforcement | Status |
| :--- | :--- | :--- | :--- |
| **Organization Management** | `/admin/organization` (`organization.manage`) | **FAIL**: `company_routes.py`, `department_routes.py`, `designation_routes.py`, `organization_routes.py` only use `get_current_user` (NO `require_permission`). `branch_routes.py` only guards `GET /`. | **CRITICAL VULNERABILITY** |
| **Salary Configuration** | `/admin/employee-salary` (`payroll.salary.manage`) | **FAIL**: `backend/app/salary/routes/*_routes.py` (all 13 route files) only use `get_current_user` (NO `require_permission`). | **CRITICAL VULNERABILITY** |
| **CTC Revision Calculator** | `/admin/payroll/ctc-calculator` (`payroll.manage`, `payroll.read`, `payroll.salary.manage`, `organization.manage`) | **FAIL**: `employee_salary_revision_routes.py` only uses `get_current_user`. `salary_preview_routes.py` has **NO** auth dependency at all. | **CRITICAL VULNERABILITY** |
