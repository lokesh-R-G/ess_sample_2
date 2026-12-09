from __future__ import annotations

from fastapi import Depends, HTTPException, status, Header, Request
from app.rbac.engine import authorize, has_permission
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.security import decode_access_token
from app.db.mongo import get_database
from bson import ObjectId




bearer_scheme = HTTPBearer(auto_error=False)


async def get_current_user(credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme)):
    if credentials is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required")
    try:
        payload = decode_access_token(credentials.credentials)
    except Exception:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")
    emp_id = payload.get("sub") or payload.get("empId")
    if not emp_id:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")

    db = get_database()
    user = await db.users.find_one({"empId": emp_id}, {"passwordHash": 0})
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")
    if not user.get("isActive", True) or user.get("status") == "inactive":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is inactive. Access denied.")
    if int(payload.get("tokenVersion", 0)) != int(user.get("tokenVersion", 0)):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session expired or revoked. Please login again.")
    # remove internal _id and sensitive fields, and convert ObjectId fields to strings for JSON serialization
    user.pop("_id", None)
    user.pop("passwordHash", None)
    for k, v in list(user.items()):
        if isinstance(v, ObjectId):
            user[k] = str(v)
    # Fetch authoritative employee mapping using canonical employeeId first
    canonical_emp_id = user.get("employeeId") or payload.get("employeeId")
    employee = None
    if canonical_emp_id:
        employee = await db.employees.find_one({"employeeId": str(canonical_emp_id)})

    if not employee:
        # Fallback to emp_id / employeeCode only when canonical employeeId is absent
        fallback_code = user.get("employeeCode") or payload.get("employeeCode") or emp_id
        if fallback_code:
            candidates = await db.employees.find({
                "$or": [{"employeeId": str(fallback_code)}, {"empId": str(fallback_code)}, {"employeeCode": str(fallback_code)}]
            }).to_list(10)
            if len(candidates) == 1:
                employee = candidates[0]
            elif len(candidates) > 1:
                # Prefer exact employeeId or empId match over employeeCode
                for c in candidates:
                    if str(c.get("employeeId") or "") == str(fallback_code) or str(c.get("empId") or "") == str(fallback_code):
                        employee = c
                        break
                if not employee:
                    employee = candidates[0]

    if employee:
        user["employeeId"] = employee.get("employeeId") or user.get("employeeId") or payload.get("employeeId")
        user["employeeCode"] = employee.get("employeeCode") or user.get("employeeCode") or emp_id
    else:
        user.setdefault("employeeId", payload.get("employeeId"))
        user.setdefault("employeeCode", payload.get("employeeCode"))

    # Fetch authoritative employment history data strictly by canonical employeeId
    hist_emp_id = user.get("employeeId")
    emp_hist = None
    if hist_emp_id:
        emp_hist = await db.employee_employment_histories.find_one({
            "employeeId": str(hist_emp_id),
            "isCurrent": True,
            "deletedAt": None
        })
        if not emp_hist:
            emp_hist = await db.employee_employment_histories.find_one({
                "employeeId": str(hist_emp_id),
                "deletedAt": None
            })

    if emp_hist:
        user["branchId"] = str(emp_hist["branchId"]) if emp_hist.get("branchId") else None
        user["companyId"] = str(emp_hist["companyId"]) if emp_hist.get("companyId") else None
        user["managerId"] = str(emp_hist["managerId"]) if emp_hist.get("managerId") else None

    emp_status = str(
        (emp_hist.get("employmentStatus") if emp_hist else None)
        or (employee.get("employmentStatus") if employee else None)
        or ""
    ).strip().lower()
    user["isTerminated"] = emp_status in {"terminated", "resigned", "exited", "separated"}

    return user


def require_roles(*allowed_roles: str):
    """Legacy role‑based guard – retained for backward compatibility only.
    New code should use ``require_permission`` instead.
    """
    async def _role_guard(user=Depends(get_current_user)):
        user_role = (user.get("role") or "").lower()
        allowed = [r.lower() for r in allowed_roles]
        if user_role not in allowed:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient permissions")
        return user

    return _role_guard


def require_permission(permission_code: str, resource_context_provider: callable | None = None):
    """Permission‑based dependency.
    * ``permission_code`` – canonical permission identifier (e.g. ``"attendance.read"``).
    * ``resource_context_provider`` – optional callable that FastAPI will natively resolve via Depends.
    If omitted, an empty context is used (only GLOBAL permissions succeed).
    """
    if resource_context_provider is None:
        async def _perm_guard_simple(user=Depends(get_current_user)):
            if not await has_permission(user, permission_code, {}):
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient permissions")
            return user
        return _perm_guard_simple
    else:
        async def _perm_guard_complex(
            user=Depends(get_current_user),
            rc=Depends(resource_context_provider)
        ):
            if not isinstance(rc, dict):
                rc = {}
            if not await has_permission(user, permission_code, rc):
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient permissions")
            return user
        return _perm_guard_complex
