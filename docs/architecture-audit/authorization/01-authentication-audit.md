# 01 - Authentication Audit

## 1. Executive Summary
The authentication system uses JWT bearer tokens (`HS256` via `PyJWT`) with `PBKDF2-HMAC-SHA256` (120,000 iterations) password hashing. No Firebase or external OAuth/SSO integration is present. While password hashing and OTP rate-limiting are solid, several critical gaps exist in session invalidation, employment termination checks, and frontend token/bootstrap fallback behavior.

## 2. Authentication Lifecycle

### 2.1 Login & Provisioning
- **Endpoint**: `POST /auth/login/` ([`backend/app/api/routes/auth.py`](file:///c:/ess/ess_sample_2/backend/app/api/routes/auth.py#L21-L58))
- **Service**: `authenticate_or_provision_user` ([`backend/app/services/auth_service.py`](file:///c:/ess/ess_sample_2/backend/app/services/auth_service.py#L105-L119))
- **Behavior**:
  1. Looks up `db.users` by `empId`.
  2. If not found, validates against active ESSL machines (`validate_employee_with_essl`) and auto-provisions a user with default role `"Employee"` and `firstLogin: True`.
  3. Checks `isActive` and `status != "inactive"`.
  4. Verifies password via `verify_password`.
  5. Issues a JWT access token containing `sub`, `empId`, `employeeId`, `employeeCode`, `role`, `roleId`, `companyId`, `branchId`, `firstLogin`, and `exp`.

### 2.2 Logout & Session Invalidation
- **Backend**: There is **no** `/auth/logout/` endpoint, no token revocation list (Redis blacklist), and no `tokenVersion` check in `get_current_user`.
- **Frontend**: `logout()` in [`src/context/AuthContext.tsx`](file:///c:/ess/ess_sample_2/src/context/AuthContext.tsx#L63-L66) calls `apiLogout()` (clears `localStorage`) and sets `user` to `null`.
- **Risk**: Compromised or logged-out JWTs remain valid until `exp` expires.

### 2.3 Password Verification & Reset (OTP)
- **Change Password**: `POST /auth/change-password/` ([`backend/app/api/routes/auth.py`](file:///c:/ess/ess_sample_2/backend/app/api/routes/auth.py#L61-L65)) verifies `currentPassword`, hashes `newPassword`, sets `firstLogin: False`, and updates `passwordUpdatedAt`.
- **Forgot Password / OTP**:
  - `POST /auth/forgot-password/`, `POST /auth/verify-reset-otp/`, `POST /auth/reset-password/` ([`backend/app/auth/forgot_password/routes/router.py`](file:///c:/ess/ess_sample_2/backend/app/auth/forgot_password/routes/router.py)).
  - Uses 6-digit `secrets.randbelow(10)` OTPs hashed with `hash_password`, 5-minute expiry, max 5 requests/hour rate limit, and `maxAttempts` enforcement.

## 3. Identity Resolution Trace
`Authenticated User (JWT sub/empId) -> db.users (empId) -> db.employees (employeeId / fallback $or [employeeId, empId, employeeCode]) -> db.employee_employment_histories (employeeId, isCurrent=True, deletedAt=None) -> companyId, branchId, managerId`

### Findings:
1. **No Employment Termination Check**: [`get_current_user`](file:///c:/ess/ess_sample_2/backend/app/dependencies.py#L17-L90) checks `user.isActive` and `user.status != "inactive"`, but does **not** check if the employee's `employmentStatus` in `db.employees` or `db.employee_employment_histories` is terminated/resigned/exited. A terminated employee whose `users.isActive` was not flipped retains full access.
2. **Stale Fallback in Frontend Bootstrap**: In [`src/context/AuthContext.tsx`](file:///c:/ess/ess_sample_2/src/context/AuthContext.tsx#L22-L35), if `getCurrentUser()` (`/auth/me/`) fails (e.g., network error or 401), the `catch` block falls back to `getStoredUser<UserProfile>()` from `localStorage`! This can keep an expired or revoked session appearing authenticated in the UI.
3. **Ambiguous Fallback Resolution**: In `get_current_user`, if `employeeId` is missing, it queries `db.employees` with `$or: [employeeId, empId, employeeCode]` and picks the first match if multiple exist.
