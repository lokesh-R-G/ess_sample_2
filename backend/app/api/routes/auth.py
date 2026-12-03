from __future__ import annotations

from datetime import timedelta

from fastapi import APIRouter, Depends

from app.core.config import get_settings
from app.core.security import create_access_token
from app.db.mongo import get_database
from app.dependencies import get_current_user
from app.models import ChangePasswordRequest, LoginRequest, TokenResponse, UserResponse
from app.services.auth_service import authenticate_or_provision_user, change_password, serialize_user
from app.scheduler.scheduler import schedule_user_sync_now
from datetime import timedelta, timezone, datetime


router = APIRouter(prefix="/auth", tags=["auth"])
settings = get_settings()


@router.post("/login/", response_model=TokenResponse)
async def login(payload: LoginRequest):
    db = get_database()
    user = await authenticate_or_provision_user(db, payload.empId, payload.password)
    user_view = await serialize_user(user)
    employee = await db.employees.find_one({"$or": [{"employeeCode": payload.empId}, {"empId": payload.empId}]})
    if employee:
        user_view["employeeId"] = employee.get("employeeId")
        user_view["employeeCode"] = employee.get("employeeCode", payload.empId)
    # If this is the user's first login, kick off a background sync for the last 90 days
    if user_view.get("firstLogin"):
        # mark processing; schedule background sync for last 90 days
        await db.users.update_one({"empId": user_view["empId"]}, {"$set": {"dataSyncStatus": "processing"}})
        from_date = datetime.now(timezone.utc) - timedelta(days=90)
        schedule_user_sync_now(user_view["empId"], from_date=from_date, to_date=None)
    token = create_access_token(
        {
            "sub": user_view["empId"],
            "empId": user_view["empId"],
            "employeeId": user_view.get("employeeId"),
            "employeeCode": user_view.get("employeeCode", user_view["empId"]),
            "role": user_view["role"],
            "roleId": user_view.get("roleId"),
            "companyId": user_view.get("companyId"),
            "branchId": user_view.get("branchId"),
            "firstLogin": user_view["firstLogin"],
            "tokenVersion": int(user.get("tokenVersion", 0)),
        },
        expires_delta=timedelta(minutes=settings.jwt_expire_minutes),
    )
    return TokenResponse(
        accessToken=token,
        empId=user_view["empId"],
        employeeId=user_view.get("employeeId"),
        employeeCode=user_view.get("employeeCode", user_view["empId"]),
        role=user_view["role"],
        firstLogin=user_view["firstLogin"],
        mustChangePassword=user_view["firstLogin"],
    )


@router.post("/change-password/", response_model=UserResponse)
async def update_password(payload: ChangePasswordRequest, current_user=Depends(get_current_user)):
    db = get_database()
    updated = await change_password(db, current_user["empId"], payload.currentPassword, payload.newPassword)
    return UserResponse(empId=updated["empId"], role=updated.get("role", "Employee"), firstLogin=bool(updated.get("firstLogin", False)))


@router.get("/me/", response_model=UserResponse)
async def me(current_user=Depends(get_current_user)):
    user_data = dict(current_user)
    if "_id" in user_data:
        del user_data["_id"]
        
    role_id = user_data.get("roleId")
    if role_id:
        from app.rbac.engine import _load_role_permissions
        role_perms = await _load_role_permissions(role_id)
        if user_data.get("isTerminated"):
            user_data["permissions"] = {
                p["permissionId"]: ["SELF"]
                for p in role_perms
                if (p["permissionId"].endswith(".read") or p["permissionId"].endswith(".view"))
                and "SELF" in [s.upper() for s in p.get("scopes", [])]
            }
        else:
            # Format as a dictionary: { "permission.id": ["SCOPE_A", "SCOPE_B"] }
            user_data["permissions"] = {
                p["permissionId"]: p.get("scopes", [])
                for p in role_perms
            }
    else:
        user_data["permissions"] = {}
        
    return UserResponse(**user_data)


@router.post("/logout/")
async def logout(current_user=Depends(get_current_user)):
    db = get_database()
    await db.users.update_one(
        {"empId": current_user["empId"]},
        {"$inc": {"tokenVersion": 1}},
    )
    return {"message": "Logged out successfully"}
