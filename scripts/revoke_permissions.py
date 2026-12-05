import argparse
import asyncio
import os
import sys
from datetime import datetime, timezone
from dotenv import dotenv_values
from motor.motor_asyncio import AsyncIOMotorClient

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
BACKEND_DIR = os.path.join(REPO_ROOT, "backend")
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)


def parse_args(argv=None):
    p = argparse.ArgumentParser(description="Safely revoke employee permission requests.")
    p.add_argument("--employee-code", required=True, help="Employee code (e.g. 1089)")
    p.add_argument("--month", type=int, help="Month number (1-12)")
    p.add_argument("--year", type=int, help="Year (e.g. 2026)")
    p.add_argument("--date", help="Exact date in DD/MM/YYYY format")
    p.add_argument("--dry-run", action="store_true", help="Preview only (default)")
    p.add_argument("--execute", action="store_true", help="Execute revocation")
    p.add_argument("--include-pending", action="store_true", help="Include PENDING permissions")
    p.add_argument("--reason", default="", help="Revocation reason (required with --execute)")
    p.add_argument("--recalculate-attendance", action="store_true", help="Targeted attendance recalculation for affected dates")
    p.add_argument("--actor", default="ADMIN_CLI", help="Actor identifier for audit logs")
    return p.parse_args(argv)


def resolve_date_filter(args):
    if args.date:
        dt = datetime.strptime(args.date, "%d/%m/%Y")
        iso = dt.strftime("%Y-%m-%d")
        return iso, iso, dt.strftime("%d/%m/%Y")
    if args.month and args.year:
        if not (1 <= args.month <= 12):
            raise ValueError("Month must be 1..12")
        start = f"{args.year:04d}-{args.month:02d}-01"
        if args.month == 12:
            end = f"{args.year:04d}-12-31"
        else:
            from datetime import date, timedelta
            nxt = date(args.year, args.month + 1, 1) - timedelta(days=1)
            end = nxt.isoformat()
        label = datetime(args.year, args.month, 1).strftime("%B %Y")
        return start, end, label
    raise ValueError("Provide either --date DD/MM/YYYY or both --month and --year")


async def run_revocation(db, args, confirm_fn=input):
    start_iso, end_iso, period_label = resolve_date_filter(args)

    # 1. Resolve current employee
    emps = await db.employees.find({"employeeCode": args.employee_code, "isCurrent": True}).to_list(None)
    if len(emps) == 0:
        raise RuntimeError(f"No current employee found for employeeCode={args.employee_code}")
    if len(emps) > 1:
        raise RuntimeError(f"Ambiguous identity: {len(emps)} current employee records found for employeeCode={args.employee_code}")

    emp = emps[0]
    emp_id = str(emp.get("employeeId"))
    if not emp_id or emp_id == "None":
        raise RuntimeError(f"Employee {args.employee_code} is missing permanent employeeId")

    # 2. Select permissions
    allowed_statuses = ["APPROVED", "PENDING"] if args.include_pending else ["APPROVED"]
    query = {
        "employeeId": emp_id,
        "approvalType": "Permission",
        "isDeleted": False,
        "status": {"$in": allowed_statuses},
        "requestData.date": {"$gte": start_iso, "$lte": end_iso},
    }
    perms = await db.approvals.find(query).to_list(None)

    print(f"Employee: {args.employee_code}")
    print(f"Permanent employeeId: {emp_id}")
    print(f"Period: {period_label}")
    print(f"Matching permissions: {len(perms)}")
    for p in perms:
        rd = p.get("requestData", {})
        print(f"  - {p['_id']} | {rd.get('date')} | {rd.get('fromTime')}-{rd.get('toTime')} | status={p.get('status')}")

    if not args.execute:
        print("DRY-RUN: No database changes performed.")
        return {"found": len(perms), "revoked": 0, "skipped": len(perms), "failed": 0, "ledger_reversals": 0}

    if not args.reason.strip():
        raise ValueError("--reason is required when --execute is specified")

    typed = confirm_fn(f"Type employee code {args.employee_code} to confirm revocation: ")
    if typed.strip() != args.employee_code:
        print("Confirmation mismatch. Aborting.")
        return {"found": len(perms), "revoked": 0, "skipped": len(perms), "failed": 0, "ledger_reversals": 0}

    now_utc = datetime.now(timezone.utc)
    revoked = 0
    skipped = 0
    failed = 0
    ledger_reversals = 0
    affected_dates = set()

    for p in perms:
        if p.get("status") in ("REJECTED", "CANCELLED", "REVOKED"):
            skipped += 1
            continue
        prev_status = p.get("status")
        history = list(p.get("approvalHistory") or [])
        history.append({
            "action": "REVOKED",
            "previousStatus": prev_status,
            "actor": args.actor,
            "reason": args.reason,
            "timestamp": now_utc.isoformat(),
        })
        await db.approvals.update_one(
            {"_id": p["_id"]},
            {"$set": {
                "status": "REVOKED",
                "previousStatus": prev_status,
                "revokedAt": now_utc,
                "revokedBy": args.actor,
                "revocationReason": args.reason,
                "approvalHistory": history,
                "updatedAt": now_utc,
            }},
        )

        # Reverse permission ledger if previously APPROVED and not already reversed
        rd = p.get("requestData", {})
        dt_str = rd.get("date")
        if dt_str:
            affected_dates.add(dt_str)
        if prev_status == "APPROVED" and not p.get("ledgerReversed") and dt_str and rd.get("fromTime") and rd.get("toTime"):
            try:
                f_dt = datetime.strptime(rd["fromTime"][:5], "%H:%M")
                t_dt = datetime.strptime(rd["toTime"][:5], "%H:%M")
                mins = max(0.0, (t_dt - f_dt).total_seconds() / 60.0)
                if mins > 0:
                    month_str = dt_str[:7]
                    await db.permission_ledgers.update_one(
                        {"employeeId": emp_id, "month": month_str},
                        {"$inc": {"consumedMinutes": -mins}, "$set": {"updatedAt": now_utc}},
                    )
                    await db.approvals.update_one({"_id": p["_id"]}, {"$set": {"ledgerReversed": True}})
                    ledger_reversals += 1
            except Exception:
                pass

        await db.audit_logs.insert_one({
            "action": "PERMISSION_REVOKED",
            "employeeId": emp_id,
            "employeeCode": args.employee_code,
            "approvalId": str(p["_id"]),
            "previousStatus": prev_status,
            "reason": args.reason,
            "actor": args.actor,
            "timestamp": now_utc,
        })
        revoked += 1

    if args.recalculate_attendance and affected_dates:
        from datetime import date as date_cls
        from app.attendance_v2.services.attendance_processor import AttendanceProcessor
        proc = AttendanceProcessor(db)
        for d_str in sorted(affected_dates):
            d_obj = date_cls.fromisoformat(d_str)
            await proc._process_employee_range(emp_id, args.employee_code, d_obj, d_obj, force=True)

    summary = {
        "found": len(perms),
        "revoked": revoked,
        "skipped": skipped,
        "failed": failed,
        "ledger_reversals": ledger_reversals,
        "affected_dates": sorted(affected_dates),
    }
    print("Execution summary:", summary)
    return summary


async def _main_async():
    args = parse_args()
    cfg = dotenv_values(os.path.join(BACKEND_DIR, ".env"))
    client = AsyncIOMotorClient(cfg["MONGODB_URI"])
    db = client[cfg["MONGODB_DB_NAME"]]
    await run_revocation(db, args)


if __name__ == "__main__":
    asyncio.run(_main_async())
