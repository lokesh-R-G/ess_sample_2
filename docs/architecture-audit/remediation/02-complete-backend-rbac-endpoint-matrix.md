# 02 — Complete Backend RBAC Endpoint Matrix

**Audit Type:** Read-Only RBAC & Authorization Audit  
**Repository:** `C:\ess\ess_sample_2`  
**Date:** 2026-12-08  

---

## Executive Summary

An AST-based scan of all FastAPI route decorators across `backend/app/` identified **763 total endpoints**:
- **38 endpoints** have **no `Depends()` authentication** (2 expected: `POST /login/`, `GET /health/`; **36 unauthenticated business/admin endpoints — FAIL**).
- **429 endpoints** use **`get_current_user` only** without `require_permission` or `require_roles` in their route signature (**FAIL / PARTIAL**).
- **296 endpoints** enforce **`require_permission(...)`**.

---

## Authoritative Seven-Role & Scope Model

| Role | Scope | Notes |
|---|---|---|
| `Employee` | `SELF` | Terminated employees retain `SELF` read-only access to historical ESS data |
| `Manager` | `TEAM` | Team-scoped approvals & views |
| `HR` | `GLOBAL` | HR & employee lifecycle |
| `Admin` | `GLOBAL` | System & org administration |
| `Accounts` | `COMPANY` | Company-scoped payroll & reimbursement |
| `Accounts MD` | `GLOBAL` | Global accounts/finance oversight |
| `Super Admin` | `GLOBAL` | Full system access |

---

## Critical RBAC Findings

### RBAC-001: Unauthenticated Debug Endpoint Exposing Payroll & Bank Data
- **Issue ID:** `RBAC-001`
- **Severity:** CRITICAL
- **Status:** CONFIRMED (`FAIL`)
- **Exact File & Line References:** `backend/app/main.py:165-198`
- **Endpoint:** `GET /api/v2/test_db_audit`
- **Actual Execution Flow:** No `Depends()` auth. Queries and dumps `payroll_runs`, `employees`, and `employee_bank_accounts`.
- **Recommended Correction:** Remove this debug endpoint immediately in P0.

### RBAC-002: 35 Unauthenticated Business/Admin Endpoints
- **Issue ID:** `RBAC-002`
- **Severity:** CRITICAL
- **Status:** CONFIRMED (`FAIL`)
- **Affected Routers & Endpoints:**
  - `backend/app/audit/routes/router.py:5` (`GET /logs`)
  - `backend/app/calendar/routes/router.py:5` (`GET /company`)
  - `backend/app/compliance/routes/router.py:5,9` (`POST /pf/register`, `POST /pt/register`)
  - `backend/app/deduction/routes/*` (5 endpoints, including `POST /manual-entry`, `POST /calculate`)
  - `backend/app/deduction_policy/routes/*` (4 endpoints)
  - `backend/app/ess/routes/router.py:5,9` (`GET /dashboard`, `GET /payslips`)
  - `backend/app/mss/routes/router.py:5,9` (`GET /dashboard`, `GET /approvals`)
  - `backend/app/leave/routes/dashboard_routes.py:4` (`GET /`)
  - `backend/app/leave_policy/routes/simulator_routes.py:4` (`POST /`)
  - `backend/app/organization_policy/routes/router.py:5,9` (`POST /create`, `POST /publish`)
  - `backend/app/payroll/routes/payroll_ledger_routes.py:11`, `payroll_summary_routes.py:11` (`POST /`)
  - `backend/app/payroll_policy/routes/*` (2 endpoints)
  - `backend/app/payslip/routes/router.py:46,54,62` (`POST /generate`, `POST /publish`, `POST /regenerate`)
  - `backend/app/pdf_service/routes/router.py:5` (`POST /generate`)
  - `backend/app/reimbursement/routes/*` (3 endpoints)
  - `backend/app/reimbursement_policy/routes/*` (2 endpoints)
  - `backend/app/report_generator/routes/router.py:5` (`GET /attendance`)
- **Recommended Correction:** Add `Depends(get_current_user)` and appropriate `require_permission(...)` + scope checks to all 35 endpoints.

### RBAC-003: Manual Attendance & Correction Endpoints Lack Role Enforcement
- **Issue ID:** `RBAC-003`
- **Severity:** CRITICAL
- **Status:** CONFIRMED (`FAIL`)
- **Exact File & Line References:**
  - `backend/app/attendance_v2/routes/admin_attendance_routes.py:436-450` (`PATCH /api/v2/attendance/admin/{employee_id}/{date_str}/manual`) — uses `Depends(get_current_user)` only; comment explicitly states *"In absence of exact roles, at least require authentication."*
  - `backend/app/attendance_v2/routes/correction_log_routes.py:22` (`POST /api/v2/attendance/correction-log/apply`) — uses `Depends(get_current_user)` only.
  - `backend/app/attendance_v2/routes/attendance_routes.py:13-42` (`POST /`, `PUT /{id}`, `DELETE /{id}`) — `get_current_user` only.
- **Security Impact:** Any authenticated `Employee` can mark themselves or any other employee `PRESENT`, `ABSENT`, or `LOP`, or apply historical attendance corrections.
- **Recommended Correction:** Enforce `require_permission` (HR / Admin / Super Admin, or Manager within TEAM scope where applicable) and validate `employee_id` scope against authenticated user's role.

---

## Module-Level Endpoint Inventory Summary (763 Endpoints)

| Module / Router Group | Total | `require_permission` | `get_current_user` Only | No Auth | Status |
|---|---|---|---|---|---|
| `api/routes/admin.py` | 8 | 8 | 0 | 0 | **PASS** |
| `api/routes/attendance.py` | 2 | 2 | 0 | 0 | **PASS** |
| `api/routes/essl_machine.py` | 5 | 5 | 0 | 0 | **PASS** |
| `api/routes/sync.py` | 2 | 2 | 0 | 0 | **PASS** |
| `organization/` | 57 | 57 | 0 | 0 | **PASS** |
| `salary/` | 65 | 65 | 0 | 0 | **PASS** |
| `scheduler/` | 2 | 2 | 0 | 0 | **PASS** |
| `employee/` | 98 | 91 | 7 | 0 | **PARTIAL** |
| `payroll/` | 41 | 35 | 3 | 3 | **PARTIAL** |
| `reimbursement/` | 10 | 7 | 0 | 3 | **PARTIAL** |
| `holiday_calendar/` | 16 | 3 | 13 | 0 | **PARTIAL** |
| `attendance_policy/` | 53 | 0 | 53 | 0 | **FAIL** |
| `attendance_v2/` | 92 | 1 | 91 | 0 | **FAIL** |
| `leave/` | 81 | 0 | 80 | 1 | **FAIL** |
| `leave_policy/` | 91 | 0 | 90 | 1 | **FAIL** |
| `permission/` | 50 | 0 | 50 | 0 | **FAIL** |
| `approval/` | 8 | 0 | 8 | 0 | **FAIL** |
| Unauthenticated Modules (`audit`, `calendar`, `compliance`, `deduction`, `deduction_policy`, `ess`, `mss`, `organization_policy`, `payroll_policy`, `payslip`, `pdf_service`, `reimbursement_policy`, `report_generator`, `main.py` debug) | 28+ | 0 | 0 | 28+ | **FAIL** |

> [!NOTE]
> The full 763-row AST-extracted endpoint inventory was generated during this audit at `C:\Users\dell\.gemini\antigravity\brain\836c583c-2b20-477e-9b70-14e237f94cbe\endpoints_ast.csv`.
