from datetime import datetime, timezone, timedelta
import pytest
from fastapi import HTTPException
from mongomock_motor import AsyncMongoMockClient
from app.approval.services.revocation_service import RevocationService

IST = timezone(timedelta(hours=5, minutes=30))


@pytest.mark.asyncio
async def test_pending_before_and_after_start():
    db = AsyncMongoMockClient()["test_rev_wf_1"]
    svc = RevocationService(db)
    await db.approvals.insert_many([
        {"_id": "lv_pend", "employeeId": "13", "reportingManagerEmployeeId": "6", "approvalType": "Leave",
         "status": "PENDING", "isDeleted": False, "requestData": {"fromDate": "2026-11-20", "toDate": "2026-11-20", "leaveType": "CL"}},
        {"_id": "pm_pend", "employeeId": "13", "reportingManagerEmployeeId": "6", "approvalType": "Permission",
         "status": "PENDING", "isDeleted": False, "requestData": {"date": "2026-11-20", "fromTime": "14:00", "toTime": "15:00"}},
    ])

    # Before start -> direct revocation
    r1 = await svc.submit_revocation("lv_pend", "13", "Plans changed", now_ist=datetime(2026, 11, 19, 18, 0, tzinfo=IST))
    assert r1 == {"status": "REVOKED", "approvalRequired": False}

    # Exactly at start -> approval required
    r2 = await svc.submit_revocation("pm_pend", "13", "Plans changed", now_ist=datetime(2026, 11, 20, 14, 0, tzinfo=IST))
    assert r2 == {"status": "REVOKED" if False else "REVOCATION_PENDING", "approvalRequired": True}


@pytest.mark.asyncio
async def test_approved_revocation_rbac_and_ledger_reversals():
    db = AsyncMongoMockClient()["test_rev_wf_2"]
    svc = RevocationService(db)
    await db.leave_ledgers.insert_one({"employeeId": "13", "calendarYear": 2026, "leaveType": "CL", "consumed": 1.0, "availableBalance": 4.0})
    await db.permission_ledgers.insert_one({"employeeId": "13", "month": "2026-11", "consumedMinutes": 60.0})
    await db.approvals.insert_many([
        {"_id": "lv_app", "employeeId": "13", "reportingManagerEmployeeId": "6", "approvalType": "Leave",
         "status": "APPROVED", "isDeleted": False, "consumedLeaveDays": 1.0,
         "requestData": {"fromDate": "2026-11-25", "toDate": "2026-11-25", "leaveType": "CL"}},
        {"_id": "pm_app", "employeeId": "13", "reportingManagerEmployeeId": "6", "approvalType": "Permission",
         "status": "APPROVED", "isDeleted": False,
         "requestData": {"date": "2026-11-26", "fromTime": "10:00", "toTime": "11:00"}},
    ])

    # Ownership check
    with pytest.raises(HTTPException) as exc:
        await svc.submit_revocation("lv_app", "99", "Not mine")
    assert exc.value.status_code == 403

    # Submit revocation for approved leave & permission
    await svc.submit_revocation("lv_app", "13", "Cancel leave", now_ist=datetime(2026, 11, 24, 10, 0, tzinfo=IST))
    await svc.submit_revocation("pm_app", "13", "Cancel perm", now_ist=datetime(2026, 11, 24, 10, 0, tzinfo=IST))

    # Duplicate revocation prevented
    with pytest.raises(HTTPException) as exc_dup:
        await svc.submit_revocation("lv_app", "13", "Again")
    assert exc_dup.value.status_code == 400

    # Self-approval forbidden
    with pytest.raises(HTTPException) as exc_self:
        await svc.decide_revocation("lv_app", "13", "APPROVED")
    assert exc_self.value.status_code == 403

    # Wrong manager forbidden
    with pytest.raises(HTTPException) as exc_mgr:
        await svc.decide_revocation("lv_app", "99", "APPROVED")
    assert exc_mgr.value.status_code == 403

    # Authorized manager approves both
    d1 = await svc.decide_revocation("lv_app", "6", "APPROVED")
    assert d1["status"] == "REVOKED"
    d2 = await svc.decide_revocation("pm_app", "6", "APPROVED")
    assert d2["status"] == "REVOKED"

    # Verify ledger reversals
    ll = await db.leave_ledgers.find_one({"employeeId": "13", "leaveType": "CL"})
    assert ll["consumed"] == 0.0 and ll["availableBalance"] == 5.0
    pl = await db.permission_ledgers.find_one({"employeeId": "13", "month": "2026-11"})
    assert pl["consumedMinutes"] == 0.0

    # Already revoked cannot be revoked again
    with pytest.raises(HTTPException):
        await svc.submit_revocation("lv_app", "13", "Again")


def test_http_revocation_endpoints_registered():
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from types import SimpleNamespace
    from app.approval.routes.router import router as approval_router, get_controller, get_current_user

    db = AsyncMongoMockClient()["test_rev_http"]
    import asyncio
    asyncio.run(db.approvals.insert_one({
        "_id": "http_lv_1", "employeeId": "13", "reportingManagerEmployeeId": "6",
        "approvalType": "Leave", "status": "APPROVED", "isDeleted": False,
        "requestData": {"fromDate": "2026-12-20", "toDate": "2026-12-20", "leaveType": "CL"},
    }))

    test_app = FastAPI()
    test_app.include_router(approval_router, prefix="/api/v2/approval")
    test_app.dependency_overrides[get_controller] = lambda: SimpleNamespace(service=SimpleNamespace(db=db))

    # Employee 13 submits revocation
    test_app.dependency_overrides[get_current_user] = lambda: {"employeeId": "13", "role": "employee"}
    client = TestClient(test_app)
    r1 = client.post("/api/v2/approval/http_lv_1/revoke", json={"reason": "Cancel trip"})
    assert r1.status_code == 200
    assert r1.json()["status"] == "REVOCATION_PENDING"

    # Manager 6 approves revocation
    test_app.dependency_overrides[get_current_user] = lambda: {"employeeId": "6", "role": "manager"}
    r2 = client.post("/api/v2/approval/http_lv_1/revoke/decide", json={"decision": "APPROVED", "remarks": "OK"})
    assert r2.status_code == 200
    assert r2.json()["status"] == "REVOKED"


@pytest.mark.skip(reason="Redis is not available or used in the current environment")
@pytest.mark.asyncio
async def test_http_endpoints_revoke_and_decide():
    from httpx import AsyncClient, ASGITransport
    from app.main import app
    from app.approval.routes.router import get_controller, get_current_user
    from app.approval.controllers.approval_controller import ApprovalController
    from app.approval.services.approval_service import ApprovalService

    db = AsyncMongoMockClient()["test_rev_http"]
    await db.approvals.insert_one({
        "_id": "http_lv_1", "employeeId": "13", "reportingManagerEmployeeId": "6",
        "approvalType": "Leave", "status": "APPROVED", "isDeleted": False,
        "requestData": {"fromDate": "2026-11-25", "toDate": "2026-11-25", "leaveType": "CL"},
    })

    ctrl = ApprovalController(ApprovalService(db))
    current_user = {"employeeId": "13", "role": "employee", "roleId": "employee"}

    app.dependency_overrides[get_controller] = lambda: ctrl
    app.dependency_overrides[get_current_user] = lambda: current_user
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            r1 = await ac.post("/api/v2/approval/http_lv_1/revoke", json={"reason": "Need to cancel"})
            assert r1.status_code == 200
            assert r1.json() == {"status": "REVOKED" if False else "REVOCATION_PENDING", "approvalRequired": True}

            # Self-approval via HTTP -> 403
            r_self = await ac.post("/api/v2/approval/http_lv_1/revoke/decide", json={"decision": "APPROVED"})
            assert r_self.status_code == 403

            # Manager approves via HTTP -> 200
            current_user.update({"employeeId": "6", "role": "manager", "roleId": "manager"})
            r_mgr = await ac.post("/api/v2/approval/http_lv_1/revoke/decide", json={"decision": "APPROVED", "remarks": "OK"})
            assert r_mgr.status_code == 200
            assert r_mgr.json() == {"status": "REVOKED", "decision": "APPROVED"}
    finally:
        app.dependency_overrides.clear()
