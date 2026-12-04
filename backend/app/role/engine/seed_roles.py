import logging
from datetime import datetime
from typing import List, Dict, Any

from motor.motor_asyncio import AsyncIOMotorDatabase

# Import canonical permissions
from app.permission.engine.seed_permissions import CANONICAL_PERMISSIONS

# Role definitions
ROLES: List[Dict[str, Any]] = [
    {"roleId": "employee", "name": "Employee", "description": "Standard employee role", "scope": "SELF"},
    {"roleId": "manager", "name": "Manager", "description": "Manager role", "scope": "TEAM"},
    {"roleId": "hr", "name": "HR", "description": "Human resources", "scope": "GLOBAL"},
    {"roleId": "admin", "name": "Admin", "description": "Administrator", "scope": "GLOBAL"},
    {"roleId": "accounts", "name": "Accounts", "description": "Accounts department", "scope": "COMPANY"},
    {"roleId": "accounts_md", "name": "Accounts MD", "description": "Accounts Managing Director", "scope": "GLOBAL"},
    {"roleId": "super_admin", "name": "Super Admin", "description": "Super administrator", "scope": "GLOBAL"},
]

# Explicit per-role permission matrix (source of truth)
ROLE_PERMISSION_MATRIX: Dict[str, Dict[str, List[str]]] = {
    "employee": {
        "employee.read": ["SELF"],
        "attendance.read": ["SELF"],
        "leave.read": ["SELF"],
        "leave.apply": ["SELF"],
        "reimbursement.read": ["SELF"],
        "reimbursement.create": ["SELF"],
        "payroll.read": ["SELF"],
        "payroll.salary.read": ["SELF"],
        "payroll.pf.read": ["SELF"],
        "payroll.esi.read": ["SELF"],
    },
    "manager": {
        "employee.read": ["SELF", "TEAM"],
        "attendance.read": ["SELF", "TEAM"],
        "leave.read": ["SELF", "TEAM"],
        "leave.apply": ["SELF"],
        "leave.approve": ["TEAM"],
        "reimbursement.read": ["SELF", "TEAM"],
        "reimbursement.create": ["SELF"],
        "reimbursement.approve": ["TEAM"],
        "payroll.read": ["SELF"],
        "payroll.salary.read": ["SELF"],
        "payroll.pf.read": ["SELF"],
        "payroll.esi.read": ["SELF"],
        "organization.read": ["COMPANY"],
    },
    "hr": {
        "employee.read": ["GLOBAL"],
        "employee.manage": ["GLOBAL"],
        "payroll.read": ["GLOBAL"],
        "payroll.salary.read": ["GLOBAL"],
        "payroll.salary.manage": ["GLOBAL"],
        "payroll.pf.read": ["GLOBAL"],
        "payroll.esi.read": ["GLOBAL"],
        "attendance.read": ["GLOBAL"],
        "organization.read": ["GLOBAL"],
        "leave.read": ["SELF"],
        "leave.apply": ["SELF"],
        "reimbursement.read": ["SELF"],
        "reimbursement.create": ["SELF"],
    },
    "admin": {
        "organization.read": ["GLOBAL"],
        "organization.manage": ["GLOBAL"],
        "attendance.read": ["GLOBAL"],
        "attendance.manage": ["GLOBAL"],
        "attendance.sync": ["GLOBAL"],
        "essl.sync": ["GLOBAL"],
        "essl.recovery_sync": ["GLOBAL"],
        "essl_machine.view": ["GLOBAL"],
        "essl_machine.manage": ["GLOBAL"],
        "policy.attendance.manage": ["GLOBAL"],
        "policy.leave.manage": ["GLOBAL"],
        "policy.reimbursement.manage": ["GLOBAL"],
        "policy.weekly_off.manage": ["GLOBAL"],
        "policy.shift.manage": ["GLOBAL"],
        "scheduler.configure": ["GLOBAL"],
        "employee.read": ["GLOBAL"],
        "leave.read": ["SELF"],
        "leave.apply": ["SELF"],
        "reimbursement.read": ["SELF"],
        "reimbursement.create": ["SELF"],
        "payroll.read": ["SELF"],
        "payroll.salary.read": ["SELF"],
        "payroll.pf.read": ["SELF"],
        "payroll.esi.read": ["SELF"],
    },
    "accounts": {
        "payroll.read": ["COMPANY"],
        "payroll.branch_summary.read": ["COMPANY"],
        "payroll.cycle.read": ["COMPANY"],
        "reimbursement.read": ["COMPANY"],
        "reimbursement.manage": ["COMPANY"],
        "organization.read": ["COMPANY"],
        "employee.read": ["SELF"],
        "attendance.read": ["SELF"],
        "leave.read": ["SELF"],
        "leave.apply": ["SELF"],
        "reimbursement.create": ["SELF"],
        "payroll.salary.read": ["SELF"],
        "payroll.pf.read": ["SELF"],
        "payroll.esi.read": ["SELF"],
    },
    "accounts_md": {
        "payroll.read": ["GLOBAL"],
        "payroll.cycle.read": ["GLOBAL"],
        "payroll.cycle.manage": ["GLOBAL"],
        "payroll.calculate": ["GLOBAL"],
        "payroll.publish": ["GLOBAL"],
        "payroll.branch_summary.read": ["GLOBAL"],
        "payroll.pf.read": ["GLOBAL"],
        "payroll.esi.read": ["GLOBAL"],
        "organization.read": ["GLOBAL"],
        "employee.read": ["SELF"],
        "attendance.read": ["SELF"],
        "leave.read": ["SELF"],
        "leave.apply": ["SELF"],
        "reimbursement.read": ["SELF"],
        "reimbursement.create": ["SELF"],
        "payroll.salary.read": ["SELF"],
    },
    "super_admin": {
        perm["permissionId"]: ["GLOBAL"] for perm in CANONICAL_PERMISSIONS
    },
}


async def _get_next_history_version(db: AsyncIOMotorDatabase, role_id: str, perm_id: str) -> int:
    latest = await db.role_permission_history.find(
        {"roleId": role_id, "permissionId": perm_id}
    ).sort("version", -1).limit(1).to_list(length=1)
    if latest:
        return int(latest[0].get("version", 0)) + 1
    return 1


async def seed_roles_and_mappings(db: AsyncIOMotorDatabase | None = None) -> Dict[str, Any]:
    """Idempotently seed roles and role‑permission mappings.

    Returns a summary dict with counts of created roles, created mappings, history entries added, and any conflicts.
    """
    from app.db.mongo import get_database

    if db is None:
        db = get_database()

    created_roles = 0
    created_mappings = 0
    added_history = 0
    conflicts: List[Dict[str, Any]] = []

    # Seed roles
    for role in ROLES:
        now = datetime.utcnow()
        role_doc = {
            "roleId": role["roleId"],
            "name": role["name"],
            "description": role.get("description"),
            "isActive": True,
            "version": 1,
            "createdAt": now,
            "updatedAt": now,
        }
        existing = await db.roles.find_one({"roleId": role["roleId"]})
        if not existing:
            await db.roles.insert_one(role_doc)
            created_roles += 1
        # No update of existing role to keep idempotency.

    # Seed role_permission mappings from ROLE_PERMISSION_MATRIX
    for role in ROLES:
        role_id = role["roleId"]
        role_matrix = ROLE_PERMISSION_MATRIX.get(role_id, {})
        allowed_perm_ids = set(role_matrix.keys())

        # Remove any stale permissions not in the approved matrix
        await db.role_permissions.delete_many({
            "roleId": role_id,
            "permissionId": {"$nin": list(allowed_perm_ids)},
        })

        for perm_id, scopes in role_matrix.items():
            now = datetime.utcnow()
            existing = await db.role_permissions.find_one({"roleId": role_id, "permissionId": perm_id})
            if not existing:
                next_version = await _get_next_history_version(db, role_id, perm_id)
                mapping_doc = {
                    "roleId": role_id,
                    "permissionId": perm_id,
                    "scopes": scopes,
                    "isActive": True,
                    "version": next_version,
                    "effectiveFrom": None,
                    "effectiveTo": None,
                    "createdAt": now,
                    "updatedAt": now,
                    "createdBy": None,
                    "updatedBy": None,
                }
                await db.role_permissions.insert_one(mapping_doc)
                created_mappings += 1
                history_doc = {
                    "roleId": role_id,
                    "permissionId": perm_id,
                    "previousScopes": None,
                    "newScopes": scopes,
                    "previousState": None,
                    "newState": True,
                    "changeType": "ADD",
                    "version": next_version,
                    "changedBy": None,
                    "changedAt": now,
                    "reason": "Initial seed" if next_version == 1 else "Re-added during seed",
                }
                await db.role_permission_history.insert_one(history_doc)
                added_history += 1
            else:
                existing_scopes = existing.get("scopes") or []
                if existing.get("scope"):
                    existing_scopes = [existing.get("scope")]

                if set(existing_scopes) != set(scopes) or not existing.get("isActive", True):
                    next_version = max(
                        await _get_next_history_version(db, role_id, perm_id),
                        int(existing.get("version", 1)) + 1,
                    )
                    history_doc = {
                        "roleId": role_id,
                        "permissionId": perm_id,
                        "previousScopes": existing_scopes,
                        "newScopes": scopes,
                        "previousState": existing.get("isActive"),
                        "newState": True,
                        "changeType": "UPDATE",
                        "version": next_version,
                        "changedBy": None,
                        "changedAt": now,
                        "reason": "Scope or state change during reseed",
                    }
                    await db.role_permission_history.insert_one(history_doc)
                    added_history += 1

                    update_dict = {"scopes": scopes, "isActive": True, "updatedAt": now, "version": next_version}
                    if "scope" in existing:
                        update_dict["scope"] = None

                    await db.role_permissions.update_one(
                        {"_id": existing["_id"]},
                        {"$set": update_dict}
                    )
                # No action needed when existing scopes and active state match matrix.

    from app.rbac.engine import clear_role_permission_cache
    clear_role_permission_cache()

    return {
        "created_roles": created_roles,
        "created_mappings": created_mappings,
        "added_history": added_history,
        "conflicts": conflicts,
    }

if __name__ == "__main__":
    import asyncio
    from app.db.mongo import get_database

    async def main():
        db = get_database()
        result = await seed_roles_and_mappings(db)
        print("Seed result:", result)
        if result["conflicts"]:
            import sys
            sys.exit(1)

    asyncio.run(main())
