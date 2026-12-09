import pytest
from mongomock_motor import AsyncMongoMockClient
from app.reimbursement.services.reimbursement_service import ReimbursementService


@pytest.mark.asyncio
async def test_reimbursement_happy_path_and_payroll_eligibility():
    db = AsyncMongoMockClient()["test_phase4_happy"]
    await db.employee_employment_histories.insert_one({
        "employeeId": "EMP1", "managerId": "MGR1", "isCurrent": True, "deletedAt": None
    })
    await db.reimbursement_claims.insert_one({
        "id": "CLM1", "claimId": "CLM1", "employeeId": "EMP1", "companyId": "COMP1",
        "status": "SUBMITTED", "payrollEligible": False, "calculatedAmount": 500.0
    })

    svc = ReimbursementService(db)
    # Manager approval -> HOD_APPROVED (not payroll eligible)
    res_hod = await svc.process_hod_action("CLM1", "MGR1", "APPROVE", "OK")
    assert res_hod["newStatus"] == "HOD_APPROVED"
    assert (await db.reimbursement_claims.find_one({"id": "CLM1"}))["payrollEligible"] is False

    # Accounts final approval -> PAYROLL_ELIGIBLE
    res_acc = await svc.process_accounts_action("CLM1", "ACC1", "APPROVE", "Paid")
    assert res_acc["newStatus"] == "PAYROLL_ELIGIBLE"
    claim = await db.reimbursement_claims.find_one({"id": "CLM1"})
    assert claim["payrollEligible"] is True
    assert claim["approvedAmount"] == 500.0


@pytest.mark.asyncio
async def test_reimbursement_rejections_never_enter_payroll():
    db = AsyncMongoMockClient()["test_phase4_reject"]
    await db.employee_employment_histories.insert_one({
        "employeeId": "EMP1", "managerId": "MGR1", "isCurrent": True, "deletedAt": None
    })
    await db.reimbursement_claims.insert_one({
        "id": "CLM_R1", "claimId": "CLM_R1", "employeeId": "EMP1", "companyId": "COMP1",
        "status": "SUBMITTED", "payrollEligible": False, "calculatedAmount": 300.0
    })
    svc = ReimbursementService(db)
    res = await svc.process_hod_action("CLM_R1", "MGR1", "REJECT", "No receipt")
    assert res["newStatus"] == "HOD_REJECTED"
    assert (await db.reimbursement_claims.find_one({"id": "CLM_R1"}))["payrollEligible"] is False


@pytest.mark.asyncio
async def test_accounts_modification_requires_manager_reapproval_and_audit():
    db = AsyncMongoMockClient()["test_phase4_mod"]
    await db.employee_employment_histories.insert_one({
        "employeeId": "EMP1", "managerId": "MGR1", "isCurrent": True, "deletedAt": None
    })
    await db.reimbursement_claims.insert_one({
        "id": "CLM2", "claimId": "CLM2", "employeeId": "EMP1", "companyId": "COMP1",
        "status": "SUBMITTED", "payrollEligible": False, "calculatedAmount": 500.0
    })
    svc = ReimbursementService(db)

    await svc.process_hod_action("CLM2", "MGR1", "APPROVE", "Initial OK")
    await db.reimbursement_claims.update_one(
        {"id": "CLM2"},
        {"$set": {"status": "PENDING_MANAGER_REVIEW", "amount": 350.0, "payrollEligible": False}}
    )

    # Accounts cannot bypass Manager reapproval
    with pytest.raises(ValueError, match="Invalid state transition"):
        await svc.process_accounts_action("CLM2", "ACC1", "APPROVE")

    # Manager sees claim in pending queue & re-approves
    pending_mgr = await svc.get_hod_pending_claims("COMP1", "MGR1")
    assert len(pending_mgr) == 1
    await svc.process_hod_action("CLM2", "MGR1", "APPROVE", "Re-approved")

    # Accounts final approval -> PAYROLL_ELIGIBLE with modified amount
    await svc.process_accounts_action("CLM2", "ACC1", "APPROVE", "Final OK")
    claim = await db.reimbursement_claims.find_one({"id": "CLM2"})
    assert claim["status"] == "PAYROLL_ELIGIBLE"
    assert claim["approvedAmount"] == 350.0

    # Duplicate approval attempt rejected
    with pytest.raises(ValueError, match="Invalid state transition"):
        await svc.process_accounts_action("CLM2", "ACC1", "APPROVE")

    logs = await db.reimbursement_audit_logs.find({"claimId": "CLM2"}).to_list(length=10)
    assert len(logs) == 3


@pytest.mark.asyncio
async def test_unauthorized_manager_blocked():
    db = AsyncMongoMockClient()["test_phase4_rbac"]
    await db.employee_employment_histories.insert_one({
        "employeeId": "EMP1", "managerId": "MGR1", "isCurrent": True, "deletedAt": None
    })
    await db.reimbursement_claims.insert_one({
        "id": "CLM3", "claimId": "CLM3", "employeeId": "EMP1", "companyId": "COMP1",
        "status": "SUBMITTED", "payrollEligible": False, "calculatedAmount": 100.0
    })
    svc = ReimbursementService(db)
    with pytest.raises(ValueError, match="Unauthorized"):
        await svc.process_hod_action("CLM3", "OTHER_MGR", "APPROVE")
