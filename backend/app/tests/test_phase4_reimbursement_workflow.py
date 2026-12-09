import pytest
from mongomock_motor import AsyncMongoMockClient
from app.reimbursement.services.reimbursement_service import ReimbursementService


@pytest.mark.asyncio
async def test_reimbursement_state_machine_and_audit_logs():
    db = AsyncMongoMockClient()["test_phase4_reimb"]
    await db.employee_employment_histories.insert_one({
        "employeeId": "EMP1",
        "managerId": "MGR1",
        "isCurrent": True,
        "deletedAt": None,
    })
    await db.reimbursement_claims.insert_one({
        "id": "CLM1",
        "claimId": "CLM1",
        "employeeId": "EMP1",
        "companyId": "COMP1",
        "status": "SUBMITTED",
        "payrollEligible": False,
        "calculatedAmount": 500.0,
    })

    svc = ReimbursementService(db)

    # Accounts cannot approve before Manager
    with pytest.raises(ValueError, match="Invalid state transition"):
        await svc.process_accounts_action("CLM1", "ACC1", "APPROVE")

    # Manager approves -> HOD_APPROVED (not yet payroll eligible)
    res_hod = await svc.process_hod_action("CLM1", "MGR1", "APPROVE", "Looks good")
    assert res_hod["newStatus"] == "HOD_APPROVED"
    claim = await db.reimbursement_claims.find_one({"id": "CLM1"})
    assert claim["payrollEligible"] is False

    # Simulate Accounts modification -> PENDING_MANAGER_REVIEW
    await db.reimbursement_claims.update_one({"id": "CLM1"}, {"$set": {"status": "PENDING_MANAGER_REVIEW", "amount": 400.0}})
    pending_mgr = await svc.get_hod_pending_claims("COMP1", "MGR1")
    assert len(pending_mgr) == 1

    # Manager re-approves -> HOD_APPROVED
    await svc.process_hod_action("CLM1", "MGR1", "APPROVE", "Re-approved")

    # Accounts final approval -> PAYROLL_ELIGIBLE
    res_acc = await svc.process_accounts_action("CLM1", "ACC1", "APPROVE", "Final OK")
    assert res_acc["newStatus"] == "PAYROLL_ELIGIBLE"
    claim = await db.reimbursement_claims.find_one({"id": "CLM1"})
    assert claim["payrollEligible"] is True
    assert claim["approvedAmount"] == 400.0

    # Immutable audit logs created for all 3 transitions
    logs = await db.reimbursement_audit_logs.find({"claimId": "CLM1"}).to_list(length=10)
    assert len(logs) == 3
