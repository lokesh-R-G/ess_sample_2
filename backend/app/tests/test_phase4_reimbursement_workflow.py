"""Service-level workflow tests; these do not prove Mongo transaction safety.

Transaction and concurrency guarantees require the isolated replica-set suite.
"""

import pytest
from mongomock_motor import AsyncMongoMockClient

from app.reimbursement.repositories.claim_identity import ClaimIdentityError, resolve_claim_by_id
from app.reimbursement.schemas import TripSheetRequest
from app.reimbursement.services.reimbursement_service import ReimbursementService


async def _unit_only_transaction(operation):
    """Explicit non-transactional adapter for business-rule unit tests only."""
    return await operation(None)


def _service(db):
    return ReimbursementService(db, transaction_runner=_unit_only_transaction)


async def _seed_manager(db, employee_id="EMP1", manager_id="MGR1"):
    await db.employee_employment_histories.insert_one({
        "employeeId": employee_id,
        "managerId": manager_id,
        "isCurrent": True,
        "deletedAt": None,
    })


@pytest.mark.asyncio
async def test_reimbursement_happy_path_and_payroll_eligibility():
    db = AsyncMongoMockClient()["test_phase4_happy"]
    await _seed_manager(db)
    await db.reimbursement_claims.insert_one({
        "id": "CLM1", "claimId": "CLM1", "employeeId": "EMP1", "companyId": "COMP1",
        "status": "SUBMITTED", "payrollEligible": False, "calculatedAmount": 500.0,
        "proposedAmount": 500.0, "revision": 0,
    })

    svc = _service(db)
    res_hod = await svc.process_hod_action("CLM1", "MGR1", "APPROVE", "OK", 0)
    assert res_hod["newStatus"] == "HOD_APPROVED"
    claim = await db.reimbursement_claims.find_one({"id": "CLM1"})
    assert claim["payrollEligible"] is False
    assert claim["managerApprovedRevision"] == 0

    res_acc = await svc.process_accounts_action("CLM1", "ACC1", "APPROVE", "Final review", 0)
    assert res_acc["newStatus"] == "PAYROLL_ELIGIBLE"
    claim = await db.reimbursement_claims.find_one({"id": "CLM1"})
    assert claim["payrollEligible"] is True
    assert claim["approvedAmount"] == 500.0
    assert claim["accountsApprovedRevision"] == claim["revision"] == 0


@pytest.mark.asyncio
async def test_reimbursement_rejections_never_enter_payroll():
    db = AsyncMongoMockClient()["test_phase4_reject"]
    await _seed_manager(db)
    await db.reimbursement_claims.insert_one({
        "id": "CLM_R1", "claimId": "CLM_R1", "employeeId": "EMP1", "companyId": "COMP1",
        "status": "SUBMITTED", "payrollEligible": False, "calculatedAmount": 300.0,
        "proposedAmount": 300.0, "revision": 0,
    })
    svc = _service(db)
    res = await svc.process_hod_action("CLM_R1", "MGR1", "REJECT", "No receipt", 0)
    assert res["newStatus"] == "HOD_REJECTED"
    claim = await db.reimbursement_claims.find_one({"id": "CLM_R1"})
    assert claim["payrollEligible"] is False
    with pytest.raises(ValueError, match="Invalid state transition"):
        await svc.process_accounts_action("CLM_R1", "ACC1", "APPROVE", expected_revision=0)


@pytest.mark.asyncio
async def test_accounts_modification_requires_manager_reapproval_and_audit():
    db = AsyncMongoMockClient()["test_phase4_mod"]
    await _seed_manager(db)
    await db.reimbursement_claims.insert_one({
        "id": "CLM2", "claimId": "CLM2", "employeeId": "EMP1", "companyId": "COMP1",
        "status": "SUBMITTED", "payrollEligible": False, "calculatedAmount": 500.0,
        "proposedAmount": 500.0, "revision": 0,
        "originalInputs": {"distanceKm": 10},
        "originalCalculation": {"calculatedAmount": 500.0},
    })
    svc = _service(db)
    await svc.process_hod_action("CLM2", "MGR1", "APPROVE", "Initial OK", 0)

    modified = await svc.modify_claim("CLM2", "ACC1", None, 350.0, "Receipt correction", 0)
    assert modified["newStatus"] == "PENDING_MANAGER_REVIEW"
    claim = await db.reimbursement_claims.find_one({"id": "CLM2"})
    assert claim["revision"] == 1
    assert claim["originalCalculation"]["calculatedAmount"] == 500.0
    assert claim["proposedOverride"]["amount"] == 350.0
    assert claim["payrollEligible"] is False

    with pytest.raises(ValueError, match="Invalid state transition"):
        await svc.process_accounts_action("CLM2", "ACC1", "APPROVE", expected_revision=1)

    pending_mgr = await svc.get_hod_pending_claims("COMP1", "MGR1")
    assert len(pending_mgr) == 1
    await svc.process_hod_action("CLM2", "MGR1", "APPROVE", "Re-approved", 1)
    await svc.process_accounts_action("CLM2", "ACC1", "APPROVE", "Final OK", 1)
    claim = await db.reimbursement_claims.find_one({"id": "CLM2"})
    assert claim["status"] == "PAYROLL_ELIGIBLE"
    assert claim["approvedAmount"] == 350.0
    assert claim["accountsApprovedRevision"] == claim["managerApprovedRevision"] == 1

    with pytest.raises(ValueError, match="Invalid state transition"):
        await svc.process_accounts_action("CLM2", "ACC1", "APPROVE", expected_revision=1)
    logs = await db.reimbursement_audit_logs.find({"claimId": "CLM2"}).to_list(length=10)
    assert len(logs) == 4


@pytest.mark.asyncio
async def test_unauthorized_manager_blocked():
    db = AsyncMongoMockClient()["test_phase4_rbac"]
    await _seed_manager(db)
    await db.reimbursement_claims.insert_one({
        "id": "CLM3", "claimId": "CLM3", "employeeId": "EMP1", "companyId": "COMP1",
        "status": "SUBMITTED", "payrollEligible": False, "calculatedAmount": 100.0,
        "proposedAmount": 100.0, "revision": 0,
    })
    svc = _service(db)
    with pytest.raises(ValueError, match="Unauthorized"):
        await svc.process_hod_action("CLM3", "OTHER_MGR", "APPROVE", expected_revision=0)
    claim = await db.reimbursement_claims.find_one({"id": "CLM3"})
    assert claim["status"] == "SUBMITTED"
    assert await db.reimbursement_audit_logs.count_documents({"claimId": "CLM3"}) == 0


@pytest.mark.asyncio
async def test_invalid_action_and_ambiguous_claim_identity_fail_closed():
    db = AsyncMongoMockClient()["test_phase4_identity"]
    await _seed_manager(db)
    await db.reimbursement_claims.insert_one({
        "id": "CLM4", "claimId": "CLM4", "employeeId": "EMP1", "companyId": "COMP1",
        "status": "SUBMITTED", "revision": 0,
    })
    svc = _service(db)
    with pytest.raises(ValueError, match="APPROVE or REJECT"):
        await svc.process_hod_action("CLM4", "MGR1", "APPROVE_AND_PAY", expected_revision=0)
    claim = await db.reimbursement_claims.find_one({"claimId": "CLM4"})
    assert claim["status"] == "SUBMITTED"
    assert await db.reimbursement_audit_logs.count_documents({"claimId": "CLM4"}) == 0

    await db.reimbursement_claims.insert_one({
        "id": "CLM4", "claimId": "OTHER", "employeeId": "EMP2", "companyId": "COMP1",
        "status": "SUBMITTED",
    })
    with pytest.raises(ClaimIdentityError) as exc_info:
        await resolve_claim_by_id(db, "CLM4")
    assert exc_info.value.status_code == 409


@pytest.mark.asyncio
async def test_manager_cannot_approve_own_claim():
    db = AsyncMongoMockClient()["test_phase4_self_approval"]
    await _seed_manager(db, employee_id="MGR1", manager_id="MGR1")
    await db.reimbursement_claims.insert_one({
        "id": "SELF1", "claimId": "SELF1", "employeeId": "MGR1", "companyId": "COMP1",
        "status": "SUBMITTED", "revision": 0,
    })
    with pytest.raises(ValueError, match="cannot approve their own"):
        await _service(db).process_hod_action("SELF1", "MGR1", "APPROVE", expected_revision=0)
    assert await db.reimbursement_audit_logs.count_documents({"claimId": "SELF1"}) == 0


@pytest.mark.asyncio
async def test_revised_claim_requires_expected_revision():
    db = AsyncMongoMockClient()["test_phase4_expected_revision"]
    await _seed_manager(db)
    await db.reimbursement_claims.insert_one({
        "id": "REV1", "claimId": "REV1", "employeeId": "EMP1", "companyId": "COMP1",
        "status": "SUBMITTED", "payrollEligible": False, "revision": 1,
        "proposedAmount": 100.0,
    })

    with pytest.raises(ValueError, match="Expected revision is required"):
        await _service(db).process_hod_action("REV1", "MGR1", "APPROVE")

    claim = await db.reimbursement_claims.find_one({"claimId": "REV1"})
    assert claim["status"] == "SUBMITTED"
    assert await db.reimbursement_audit_logs.count_documents({"claimId": "REV1"}) == 0


@pytest.mark.asyncio
async def test_expense_company_comes_from_the_unique_history_interval():
    db = AsyncMongoMockClient()["test_phase4_history"]
    await db.employee_employment_histories.insert_many([
        {"employeeId": "EMP-H", "companyId": "COMP-A", "branchId": "A-1", "effectiveFrom": "2020-01-01", "effectiveTo": "2025-01-01", "deletedAt": None},
        {"employeeId": "EMP-H", "companyId": "COMP-B", "branchId": "B-1", "effectiveFrom": "2025-01-01", "deletedAt": None},
    ])
    svc = _service(db)
    assert (await svc._resolve_expense_history("EMP-H", "2024-12-31"))["companyId"] == "COMP-A"
    assert (await svc._resolve_expense_history("EMP-H", "2025-01-01"))["companyId"] == "COMP-B"


@pytest.mark.asyncio
async def test_claim_creation_uses_expense_company_without_current_company_context():
    db = AsyncMongoMockClient()["test_phase4_create_historical_company"]
    await db.employee_employment_histories.insert_one({
        "employeeId": "EMP-H",
        "companyId": "COMP-OLD",
        "branchId": "BR-OLD",
        "effectiveFrom": "2020-01-01",
        "effectiveTo": "2025-01-01",
        "deletedAt": None,
    })
    await db.trip_allowance_policies.insert_one({
        "companyId": "COMP-OLD",
        "policyCode": "TRIP_ALL_DEFAULT",
        "ratePerKm": 10.0,
        "allowedTripTypes": ["LOCAL"],
        "effectiveFrom": "2020-01-01",
        "effectiveTo": None,
        "version": 1,
    })
    request = TripSheetRequest(
        tripDate="2024-06-01",
        fromLocation="A",
        toLocation="B",
        tripType="LOCAL",
        startOdometer=10,
        endOdometer=20,
        claimedDistance=10,
        description="Business trip",
    )

    result = await _service(db).create_trip_sheet_claim("EMP-H", None, None, request)
    claim = await db.reimbursement_claims.find_one({"claimId": result["claimId"]})
    assert claim["companyId"] == "COMP-OLD"
    assert claim["branchId"] == "BR-OLD"
    assert claim["companyIdAtExpense"] == "COMP-OLD"
