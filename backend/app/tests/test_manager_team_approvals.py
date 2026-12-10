import pytest
from unittest.mock import patch, MagicMock, AsyncMock
from app.role.engine.seed_roles import ROLE_PERMISSION_MATRIX
from app.rbac.engine import has_permission


@pytest.mark.asyncio
async def test_1_to_4_manager_role_has_team_scoped_approvals_only():
    """1-4: Manager has TEAM-scoped leave.approve and reimbursement.approve, not GLOBAL/COMPANY."""
    mgr = ROLE_PERMISSION_MATRIX["manager"]
    assert mgr["leave.approve"] == ["TEAM"]
    assert mgr["reimbursement.approve"] == ["TEAM"]
    assert "reimbursement.manage" not in mgr
    assert "attendance.manage" not in mgr
    assert "employee.manage" not in mgr
    assert "payroll.calculate" not in mgr


@pytest.mark.asyncio
async def test_5_6_manager_cannot_approve_other_team_or_company():
    """5-6: Manager TEAM scope denies requests outside their reporting team or company."""
    manager_user = {
        "employeeId": "MGR-1",
        "empId": "M100",
        "roleId": "manager",
        "companyId": "COMP-1",
    }
    mock_db = MagicMock()
    mock_db.employee_employment_histories.find_one = AsyncMock(
        side_effect=lambda q: (
            {"employeeId": q["employeeId"], "managerId": "MGR-1", "companyId": "COMP-1"}
            if q.get("employeeId") == "EMP-TEAM-1"
            else {"employeeId": q.get("employeeId"), "managerId": "MGR-2", "companyId": "COMP-1"}
        )
    )
    mock_db.employees.find_one = AsyncMock(return_value=None)

    with patch("app.rbac.engine._load_role_permissions", AsyncMock(return_value=[
        {"permissionId": "leave.approve", "scopes": ["TEAM"]},
        {"permissionId": "reimbursement.approve", "scopes": ["TEAM"]},
    ])), patch("app.rbac.engine._get_db", return_value=mock_db):
        assert await has_permission(manager_user, "leave.approve", {"empId": "EMP-TEAM-1", "companyId": "COMP-1"}) is True
        assert await has_permission(manager_user, "leave.approve", {"empId": "EMP-OTHER-TEAM", "companyId": "COMP-1"}) is False


@pytest.mark.asyncio
async def test_manager_collection_context_requires_team_permission_and_actor_identity():
    manager_user = {"employeeId": "MGR-1", "empId": "M100", "roleId": "manager"}
    with patch("app.rbac.engine._load_role_permissions", AsyncMock(return_value=[
        {"permissionId": "reimbursement.approve", "scopes": ["TEAM"]},
    ])):
        assert await has_permission(manager_user, "reimbursement.approve", {"managerId": "MGR-1"}) is True
        assert await has_permission(manager_user, "reimbursement.approve", {"managerId": "MGR-2"}) is False
        assert await has_permission(manager_user, "reimbursement.approve", {}) is False


@pytest.mark.asyncio
async def test_accounts_company_context_is_limited_to_authenticated_company():
    accounts_user = {"employeeId": "ACC-1", "empId": "A100", "roleId": "accounts", "companyId": "COMP-A"}
    with patch("app.rbac.engine._load_role_permissions", AsyncMock(return_value=[
        {"permissionId": "reimbursement.manage", "scopes": ["COMPANY"]},
    ])):
        assert await has_permission(accounts_user, "reimbursement.manage", {"companyId": "COMP-A"}) is True
        assert await has_permission(accounts_user, "reimbursement.manage", {"companyId": "COMP-B"}) is False
        assert await has_permission(accounts_user, "reimbursement.manage", {}) is False


@pytest.mark.asyncio
async def test_7_employee_cannot_approve_own_request():
    """7: Employee role does not have leave.approve or reimbursement.approve."""
    emp = ROLE_PERMISSION_MATRIX["employee"]
    assert "leave.approve" not in emp
    assert "reimbursement.approve" not in emp


@pytest.mark.asyncio
async def test_8_accounts_retains_company_reimbursement_permissions():
    """8: Accounts retains COMPANY-scoped reimbursement.read and reimbursement.manage."""
    acc = ROLE_PERMISSION_MATRIX["accounts"]
    assert acc["reimbursement.read"] == ["COMPANY"]
    assert acc["reimbursement.manage"] == ["COMPANY"]


@pytest.mark.asyncio
async def test_9_hr_and_admin_boundaries_preserved():
    """9: HR and Admin retain their existing permission boundaries."""
    hr = ROLE_PERMISSION_MATRIX["hr"]
    admin = ROLE_PERMISSION_MATRIX["admin"]
    assert "leave.approve" not in hr
    assert "leave.approve" not in admin
    assert "reimbursement.approve" not in hr
    assert "reimbursement.approve" not in admin
    assert admin["organization.manage"] == ["GLOBAL"]
    assert hr["employee.manage"] == ["GLOBAL"]


@pytest.mark.asyncio
async def test_10_super_admin_retains_global_access():
    """10: Super Admin retains GLOBAL access for all canonical permissions."""
    sa = ROLE_PERMISSION_MATRIX["super_admin"]
    assert sa["leave.approve"] == ["GLOBAL"]
    assert sa["reimbursement.approve"] == ["GLOBAL"]
    assert sa["reimbursement.manage"] == ["GLOBAL"]


@pytest.mark.asyncio
async def test_11_12_manager_cannot_modify_accounts_claims_or_attendance():
    """11-12: Manager lacks reimbursement.manage, attendance.manage, and attendance.sync."""
    mgr = ROLE_PERMISSION_MATRIX["manager"]
    assert "reimbursement.manage" not in mgr
    assert "attendance.manage" not in mgr
    assert "attendance.sync" not in mgr
