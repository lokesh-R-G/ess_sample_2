"""Real MongoDB transaction/concurrency tests for Phase 4.1.

These tests use only ESSHRMS_PHASE4_TEST_MONGODB_URI. They never fall back to
the application's configured database and skip unless the target is an
explicit isolated database on a replica set.
"""

import asyncio
import os
import uuid

import pytest
import pytest_asyncio
from motor.motor_asyncio import AsyncIOMotorClient

from app.reimbursement.services.reimbursement_service import ReimbursementService


@pytest_asyncio.fixture
async def isolated_transaction_db():
    uri = os.environ.get("ESSHRMS_PHASE4_TEST_MONGODB_URI")
    if not uri:
        pytest.skip("ESSHRMS_PHASE4_TEST_MONGODB_URI is not configured")
    client = AsyncIOMotorClient(uri, serverSelectionTimeoutMS=3000)
    db = client.get_default_database()
    if not db or not (db.name.startswith("essl_itest_") or db.name.startswith("test_phase4_")):
        client.close()
        pytest.fail("Refusing transaction test target outside isolated test database naming")
    if db.name == "essl_production":
        client.close()
        pytest.fail("Refusing to mutate the configured source database")
    try:
        hello = await client.admin.command("hello")
    except Exception:
        client.close()
        pytest.skip("Isolated MongoDB test target is unavailable")
    if not hello.get("setName"):
        client.close()
        pytest.skip("Isolated MongoDB test target is not a transaction-capable replica set")

    run_key = uuid.uuid4().hex
    try:
        yield db, run_key
    finally:
        claim_ids = [f"CON-MGR-{run_key}", f"CON-ACC-{run_key}"]
        await db.reimbursement_audit_logs.delete_many({"claimId": {"$in": claim_ids}})
        await db.reimbursement_claims.delete_many({"testRunKey": run_key})
        await db.employee_employment_histories.delete_many({"testRunKey": run_key})
        client.close()


@pytest.mark.asyncio
async def test_two_managers_cannot_commit_duplicate_approval(isolated_transaction_db):
    db, run_key = isolated_transaction_db
    claim_id = f"CON-MGR-{run_key}"
    employee_id = f"EMP-{run_key}"
    manager_id = f"MGR-{run_key}"
    await db.employee_employment_histories.insert_one({
        "employeeId": employee_id, "managerId": manager_id, "isCurrent": True,
        "deletedAt": None, "testRunKey": run_key,
    })
    await db.reimbursement_claims.insert_one({
        "id": claim_id, "claimId": claim_id, "employeeId": employee_id, "companyId": "TEST-COMPANY",
        "status": "SUBMITTED", "revision": 0, "payrollEligible": False, "testRunKey": run_key,
    })
    service = ReimbursementService(db)
    results = await asyncio.gather(
        service.process_hod_action(claim_id, manager_id, "APPROVE", expected_revision=0),
        service.process_hod_action(claim_id, manager_id, "APPROVE", expected_revision=0),
        return_exceptions=True,
    )
    assert sum(isinstance(value, dict) for value in results) == 1
    assert sum(isinstance(value, ValueError) for value in results) == 1
    claim = await db.reimbursement_claims.find_one({"claimId": claim_id})
    assert claim["status"] == "HOD_APPROVED"
    assert claim["payrollEligible"] is False
    assert await db.reimbursement_audit_logs.count_documents({"claimId": claim_id}) == 1


@pytest.mark.asyncio
async def test_two_accounts_users_cannot_commit_duplicate_final_approval(isolated_transaction_db):
    db, run_key = isolated_transaction_db
    claim_id = f"CON-ACC-{run_key}"
    employee_id = f"EMP-{run_key}"
    await db.reimbursement_claims.insert_one({
        "id": claim_id, "claimId": claim_id, "employeeId": employee_id, "companyId": "TEST-COMPANY",
        "status": "HOD_APPROVED", "revision": 0, "managerApprovedRevision": 0,
        "proposedAmount": 12.50, "payrollEligible": False, "testRunKey": run_key,
    })
    service = ReimbursementService(db)
    results = await asyncio.gather(
        service.process_accounts_action(claim_id, "ACCOUNTS-A", "APPROVE", expected_revision=0),
        service.process_accounts_action(claim_id, "ACCOUNTS-B", "APPROVE", expected_revision=0),
        return_exceptions=True,
    )
    assert sum(isinstance(value, dict) for value in results) == 1
    assert sum(isinstance(value, ValueError) for value in results) == 1
    claim = await db.reimbursement_claims.find_one({"claimId": claim_id})
    assert claim["status"] == "PAYROLL_ELIGIBLE"
    assert claim["approvedAmount"] == 12.50
    assert await db.reimbursement_audit_logs.count_documents({"claimId": claim_id}) == 1
