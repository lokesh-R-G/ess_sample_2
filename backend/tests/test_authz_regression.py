import pytest
from fastapi import HTTPException
from app.role.engine.seed_roles import ROLES, ROLE_PERMISSION_MATRIX
from app.rbac.engine import authorize


def test_no_md_role_in_seed_roles():
    role_ids = {r["roleId"] for r in ROLES}
    assert "md" not in role_ids
    assert role_ids == {"employee", "manager", "hr", "admin", "accounts", "accounts_md", "super_admin"}


def test_employee_has_no_admin_permissions():
    emp_perms = ROLE_PERMISSION_MATRIX["employee"]
    assert "organization.manage" not in emp_perms
    assert "payroll.salary.manage" not in emp_perms
    assert "scheduler.configure" not in emp_perms
    assert all(scopes == ["SELF"] for scopes in emp_perms.values())


def test_manager_cannot_approve_leave_or_reimbursement():
    mgr_perms = ROLE_PERMISSION_MATRIX["manager"]
    assert "leave.approve" not in mgr_perms
    assert "reimbursement.approve" not in mgr_perms
    assert "attendance.manage" not in mgr_perms
    assert "attendance.sync" not in mgr_perms
    assert mgr_perms["attendance.read"] == ["SELF", "TEAM"]


def test_hr_has_expected_global_permissions_only():
    hr_perms = ROLE_PERMISSION_MATRIX["hr"]
    assert hr_perms["employee.manage"] == ["GLOBAL"]
    assert hr_perms["payroll.salary.manage"] == ["GLOBAL"]
    assert hr_perms["attendance.read"] == ["GLOBAL"]
    assert "organization.manage" not in hr_perms
    assert "payroll.cycle.manage" not in hr_perms
    assert "scheduler.configure" not in hr_perms


def test_admin_has_expected_global_permissions_only():
    admin_perms = ROLE_PERMISSION_MATRIX["admin"]
    assert admin_perms["organization.manage"] == ["GLOBAL"]
    assert admin_perms["attendance.sync"] == ["GLOBAL"]
    assert admin_perms["policy.leave.manage"] == ["GLOBAL"]
    assert "payroll.salary.manage" not in admin_perms
    assert "payroll.cycle.manage" not in admin_perms


def test_accounts_md_has_expected_global_permissions_only():
    amd_perms = ROLE_PERMISSION_MATRIX["accounts_md"]
    assert amd_perms["payroll.cycle.manage"] == ["GLOBAL"]
    assert amd_perms["payroll.calculate"] == ["GLOBAL"]
    assert amd_perms["payroll.publish"] == ["GLOBAL"]
    assert "employee.manage" not in amd_perms
    assert "organization.manage" not in amd_perms


def test_accounts_has_company_scope_only():
    acc_perms = ROLE_PERMISSION_MATRIX["accounts"]
    assert acc_perms["payroll.read"] == ["COMPANY"]
    assert acc_perms["reimbursement.manage"] == ["COMPANY"]
    assert "payroll.salary.manage" not in acc_perms
    assert "payroll.calculate" not in acc_perms


@pytest.mark.asyncio
async def test_terminated_employee_read_only_enforcement():
    terminated_user = {
        "empId": "EMP001",
        "roleId": "admin",
        "isTerminated": True,
    }
    # Write permission must be denied even if roleId is admin
    with pytest.raises(HTTPException) as exc:
        await authorize(terminated_user, "organization.manage", {"empId": "EMP001"})
    assert exc.value.status_code == 403


def test_all_critical_route_directories_use_require_permission():
    import pathlib

    for directory in [
        "app/salary/routes",
        "app/organization/routes",
        "app/employee/routes",
    ]:
        for p in pathlib.Path(directory).glob("*_routes.py"):
            text = p.read_text(encoding="utf-8")
            if "require_permission" not in text:
                raise AssertionError(f"{p} is missing require_permission")
