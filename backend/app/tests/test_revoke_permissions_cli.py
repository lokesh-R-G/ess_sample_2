import os
import sys
import pytest
from mongomock_motor import AsyncMongoMockClient

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from scripts.revoke_permissions import parse_args, run_revocation


async def _seed_base(db):
    await db.employees.insert_one({"employeeId": "13", "employeeCode": "1089", "isCurrent": True})
    await db.permission_ledgers.insert_one({"employeeId": "13", "month": "2026-11", "consumedMinutes": 120.0})
    await db.approvals.insert_many([
        {"_id": "p_nov06", "employeeId": "13", "approvalType": "Permission", "status": "APPROVED", "isDeleted": False,
         "requestData": {"date": "2026-11-06", "fromTime": "05:30", "toTime": "06:30"}},
        {"_id": "p_nov19_pend", "employeeId": "13", "approvalType": "Permission", "status": "PENDING", "isDeleted": False,
         "requestData": {"date": "2026-11-19", "fromTime": "10:00", "toTime": "11:00"}},
        {"_id": "p_nov20_rej", "employeeId": "13", "approvalType": "Permission", "status": "REJECTED", "isDeleted": False,
         "requestData": {"date": "2026-11-20", "fromTime": "10:00", "toTime": "11:00"}},
        {"_id": "p_nov21_rev", "employeeId": "13", "approvalType": "Permission", "status": "REVOKED", "isDeleted": False,
         "requestData": {"date": "2026-11-21", "fromTime": "10:00", "toTime": "11:00"}},
    ])


@pytest.mark.asyncio
async def test_dry_run_and_execute_month():
    db = AsyncMongoMockClient()["test_revoke_1"]
    await _seed_base(db)

    # 1. Dry-run performs zero writes
    args_dry = parse_args(["--employee-code", "1089", "--month", "11", "--year", "2026"])
    res_dry = await run_revocation(db, args_dry)
    assert res_dry["found"] == 1
    assert res_dry["revoked"] == 0
    assert (await db.approvals.find_one({"_id": "p_nov06"}))["status"] == "APPROVED"

    # 2. Execute revokes APPROVED, reverses ledger once, preserves history
    args_exec = parse_args(["--employee-code", "1089", "--month", "11", "--year", "2026", "--execute", "--reason", "Test revoke"])
    res_exec = await run_revocation(db, args_exec, confirm_fn=lambda _: "1089")
    assert res_exec["revoked"] == 1
    assert res_exec["ledger_reversals"] == 1
    p = await db.approvals.find_one({"_id": "p_nov06"})
    assert p["status"] == "REVOKED"
    assert p["previousStatus"] == "APPROVED"
    assert len(p["approvalHistory"]) == 1
    ledger = await db.permission_ledgers.find_one({"employeeId": "13", "month": "2026-11"})
    assert ledger["consumedMinutes"] == 60.0

    # 3. Repeated revocation does not duplicate reversals
    res_rep = await run_revocation(db, args_exec, confirm_fn=lambda _: "1089")
    assert res_rep["found"] == 0
    assert res_rep["ledger_reversals"] == 0


@pytest.mark.asyncio
async def test_exact_date_and_include_pending():
    db = AsyncMongoMockClient()["test_revoke_2"]
    await _seed_base(db)

    args_excl = parse_args(["--employee-code", "1089", "--date", "19/11/2026"])
    res_excl = await run_revocation(db, args_excl)
    assert res_excl["found"] == 0

    args_incl = parse_args(["--employee-code", "1089", "--date", "19/11/2026", "--include-pending", "--execute", "--reason", "Cancel pending"])
    res_incl = await run_revocation(db, args_incl, confirm_fn=lambda _: "1089")
    assert res_incl["revoked"] == 1
    assert res_incl["ledger_reversals"] == 0


@pytest.mark.asyncio
async def test_ambiguous_employee_refused():
    db = AsyncMongoMockClient()["test_revoke_3"]
    await db.employees.insert_many([
        {"employeeId": "13", "employeeCode": "1089", "isCurrent": True},
        {"employeeId": "14", "employeeCode": "1089", "isCurrent": True},
    ])
    args = parse_args(["--employee-code", "1089", "--month", "11", "--year", "2026"])
    with pytest.raises(RuntimeError, match="Ambiguous identity"):
        await run_revocation(db, args)
