# 01 — Security and Authentication Audit

**Audit Type:** Read-Only Architecture & Security Audit  
**Repository:** `C:\ess\ess_sample_2`  
**Date:** 2026-12-08  

---

## Executive Summary

1. **Password Hash Exposure (CRITICAL — CONFIRMED):** `get_current_user` in `backend/app/dependencies.py` queries `db.users` without excluding `passwordHash`, and 4 active endpoints return raw `db.users` documents directly to the client. `PUT /api/v1/profile/{emp_id}/` also accepts an unvalidated `payload: dict`, enabling mass assignment of `role`, `roleId`, `passwordHash`, and `tokenVersion`.
2. **Token Expiry & Logout (HIGH — PARTIAL):** Server-side logout invalidation is implemented via `tokenVersion` increment in `db.users`, and JWT `exp` is validated on decode. However, there is no refresh token mechanism, and the frontend (`src/lib/api.ts`) lacks a global HTTP 401 interceptor to clear `localStorage` (`ess_auth_token`, `ess_auth_user`) and redirect on token expiry/revocation.

---

## Findings

### SEC-001: `passwordHash` Exposed in `get_current_user` and Multiple API Responses
- **Issue ID:** `SEC-001`
- **Severity:** CRITICAL
- **Status:** CONFIRMED
- **Exact File & Line References:**
  - `backend/app/dependencies.py:29-40` (`get_current_user` pops `_id` but leaves `passwordHash`)
  - `backend/app/api/routes/admin.py:290-298` (`GET /api/v1/admin/users/` returns `db.users.find({}, {"_id": 0}).to_list(length=None)`)
  - `backend/app/api/routes/profile.py:13-18` (`GET /api/v1/profile/me/` returns `dict(current_user)`)
  - `backend/app/api/routes/profile.py:23-38` (`PUT /api/v1/profile/me/` returns raw `db.users.find_one(..., {"_id": 0})`)
  - `backend/app/api/routes/profile.py:42-54` (`PUT /api/v1/profile/{emp_id}/` returns raw `db.users.find_one(..., {"_id": 0})`)
  - `backend/app/api/routes/auth.py:69-95` (`GET /api/v1/auth/me/` — mitigated by `UserResponse(**user_data)` Pydantic model)
- **Affected API Endpoints:**
  - `GET /api/v1/admin/users/`
  - `GET /api/v1/profile/me/`
  - `PUT /api/v1/profile/me/`
  - `PUT /api/v1/profile/{emp_id}/`
- **Affected DB Collections/Fields:** `users.passwordHash`, `users.tokenVersion`
- **Actual Execution Flow:** `get_current_user` fetches the full user document from `db.users`. Endpoints that return `dict(current_user)` or query `db.users` with only `{"_id": 0}` serialize `passwordHash` directly into JSON responses.
- **Root Cause:** Missing projection `{"passwordHash": 0}` in `db.users` queries and absence of Pydantic response models on profile/admin user endpoints.
- **Business & Security Impact:** Any authenticated user (or admin listing users) receives bcrypt/argon2 password hashes in browser network responses, enabling offline cracking and credential compromise.
- **Dependencies:** None (P0 standalone fix).
- **Recommended Correction:**
  1. Update `get_current_user` (`backend/app/dependencies.py`) to query with projection `{"_id": 0, "passwordHash": 0}` and explicitly strip `passwordHash` if present.
  2. Enforce explicit Pydantic `response_model` (e.g., `UserResponse`) on all user/profile endpoints.
  3. Add a centralized response sanitization helper or MongoDB projection constant `USER_SAFE_PROJECTION = {"_id": 0, "passwordHash": 0}`.
- **Regression Tests Required:** Integration tests asserting `"passwordHash" not in response.json()` for `/api/v1/admin/users/`, `/api/v1/profile/me/`, `/api/v1/profile/{emp_id}/`, and `/api/v1/auth/me/`.

---

### SEC-002: Mass Assignment Vulnerability on `PUT /api/v1/profile/{emp_id}/`
- **Issue ID:** `SEC-002`
- **Severity:** CRITICAL
- **Status:** CONFIRMED
- **Exact File & Line References:** `backend/app/api/routes/profile.py:42-54`
- **Affected API Endpoints:** `PUT /api/v1/profile/{emp_id}/`
- **Affected DB Collections/Fields:** `users` (`role`, `roleId`, `passwordHash`, `tokenVersion`, `empId`)
- **Actual Execution Flow:** Route accepts `payload: dict` and passes it directly to `db.users.update_one({"empId": emp_id}, {"$set": payload})`.
- **Root Cause:** Unvalidated `dict` request body instead of a strict Pydantic update schema.
- **Security Impact:** Privilege escalation (any caller reaching this endpoint can set `role: "SUPER_ADMIN"` or overwrite `passwordHash`).
- **Recommended Correction:** Replace `payload: dict` with a strict Pydantic `ProfileUpdateRequest` schema allowing only safe profile fields, and enforce RBAC (`require_permission`).
- **Regression Tests Required:** Test attempting to pass `role` or `passwordHash` in `PUT /api/v1/profile/{emp_id}/` and verify it is ignored/rejected.

---

### SEC-003: Missing Global HTTP 401 Interceptor & Refresh Token Flow in Frontend
- **Issue ID:** `SEC-003`
- **Severity:** HIGH
- **Status:** CONFIRMED
- **Exact File & Line References:**
  - `backend/app/core/security.py:42-52` (`create_access_token`, `decode_access_token`)
  - `backend/app/api/routes/auth.py:98-105` (`POST /api/v1/auth/logout/` increments `tokenVersion`)
  - `backend/app/dependencies.py:34-35` (validates `tokenVersion`)
  - `src/lib/api.ts:3-14, 62-73` (`localStorage` keys `ess_auth_token`, `ess_auth_user`; `request<T>()` throws `ApiError` without 401 handling)
  - `src/services/authService.ts:96-109` (`logout()` clears `localStorage` and `sessionStorage`)
- **Actual Execution Flow:** Server-side logout **is** implemented (`tokenVersion` increment), and JWT `exp` **is** validated. However, when a token expires or is revoked server-side, `src/lib/api.ts` throws `ApiError` without clearing `localStorage` or redirecting to `/login`, leaving stale user state in React/localStorage.
- **Recommended Correction:** Add a global HTTP 401 handler in `src/lib/api.ts` (`request<T>()`) that invokes `clearAuthStorage()` and redirects to `/login` (excluding `/auth/login` itself).
- **Regression Tests Required:** Frontend unit test mocking a `401` response and verifying `localStorage` is cleared and redirect is triggered.

