"""Unit tests for the existing payroll finalization guard.

These tests validate marker behavior with mongomock. They do not prove
transaction or race safety; that remains covered only by a real replica set.
"""

import pytest
from bson import ObjectId
from mongomock_motor import AsyncMongoMockClient

from app.payroll.services.payroll_run_service import PayrollRunService


@pytest.mark.asyncio
async def test_payroll_finalization_waits_for_reimbursement_recalculation():
    db = AsyncMongoMockClient()["test_phase4_payroll_finalize_pending"]
    await db.payroll_runs.insert_one({
        "_id": ObjectId(),
        "cycleId": "cycle-1",
        "companyId": "company-1",
        "status": "ADMIN_REVIEW",
        "calculationSummary": {"reimbursementRecalcRequired": ["claim-1"]},
    })

    with pytest.raises(ValueError, match="reimbursement recalculation is complete"):
        await PayrollRunService(db).update_status("cycle-1", "company-1", "FINALIZED")

    run = await db.payroll_runs.find_one({"cycleId": "cycle-1", "companyId": "company-1"})
    assert run["status"] == "ADMIN_REVIEW"


@pytest.mark.asyncio
@pytest.mark.parametrize("summary", [{}, {"reimbursementRecalcRequired": []}])
async def test_payroll_finalization_allows_no_pending_reimbursement_markers(summary):
    db = AsyncMongoMockClient()["test_phase4_payroll_finalize_clear"]
    await db.payroll_runs.insert_one({
        "_id": ObjectId(),
        "cycleId": "cycle-2",
        "companyId": "company-1",
        "status": "ADMIN_REVIEW",
        "calculationSummary": summary,
    })

    run = await PayrollRunService(db).update_status("cycle-2", "company-1", "FINALIZED")
    assert run["status"] == "FINALIZED"
