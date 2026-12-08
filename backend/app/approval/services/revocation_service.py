from datetime import datetime, timezone, timedelta
from fastapi import HTTPException
from bson import ObjectId

IST = timezone(timedelta(hours=5, minutes=30))


def _to_oid_or_str(val: str):
    try:
        return ObjectId(val)
    except Exception:
        return val


def get_requested_start_ist(doc: dict) -> datetime:
    """Resolve the requested start timestamp in IST for Leave or Permission."""
    atype = doc.get("approvalType")
    rd = doc.get("requestData", {})
    if atype == "Permission":
        d_str = rd.get("date") or rd.get("fromDate")
        t_str = rd.get("fromTime") or "00:00"
        dt = datetime.strptime(f"{d_str[:10]} {t_str[:5]}", "%Y-%m-%d %H:%M")
        return dt.replace(tzinfo=IST)
    # Leave
    d_str = rd.get("fromDate") or rd.get("date")
    half = (rd.get("halfDaySession") or rd.get("half") or "").lower()
    t_str = "14:00" if "second" in half else "00:00"
    dt = datetime.strptime(f"{d_str[:10]} {t_str}", "%Y-%m-%d %H:%M")
    return dt.replace(tzinfo=IST)


def requires_revocation_approval(doc: dict, now_ist: datetime | None = None) -> bool:
    status = doc.get("status")
    if status in ("REJECTED", "REVOKED", "CANCELLED"):
        raise HTTPException(status_code=400, detail=f"Cannot revoke request in status {status}")
    if status == "REVOCATION_PENDING":
        raise HTTPException(status_code=400, detail="A revocation request is already pending approval")
    if status == "APPROVED":
        return True
    if status == "PENDING":
        now = now_ist or datetime.now(IST)
        req_start = get_requested_start_ist(doc)
        return now >= req_start
    raise HTTPException(status_code=400, detail=f"Unsupported status for revocation: {status}")


class RevocationService:
    def __init__(self, db):
        self.db = db

    async def submit_revocation(self, approval_id: str, actor_employee_id: str, reason: str, now_ist: datetime | None = None) -> dict:
        if not reason or not reason.strip():
            raise HTTPException(status_code=400, detail="Revocation reason is required")

        doc = await self.db.approvals.find_one({"_id": _to_oid_or_str(approval_id), "isDeleted": False})
        if not doc:
            raise HTTPException(status_code=404, detail="Approval request not found")
        if str(doc.get("employeeId")) != str(actor_employee_id):
            raise HTTPException(status_code=403, detail="You can only revoke your own requests")

        needs_approval = requires_revocation_approval(doc, now_ist=now_ist)
        now_utc = datetime.now(timezone.utc)
        prev_status = doc.get("status")
        history = list(doc.get("approvalHistory") or [])

        if not needs_approval:
            history.append({
                "action": "REVOKED_DIRECT",
                "previousStatus": prev_status,
                "actor": actor_employee_id,
                "reason": reason,
                "timestamp": now_utc.isoformat(),
            })
            await self.db.approvals.update_one(
                {"_id": doc["_id"]},
                {"$set": {
                    "status": "REVOKED",
                    "previousStatus": prev_status,
                    "revokedAt": now_utc,
                    "revokedBy": actor_employee_id,
                    "revocationReason": reason,
                    "approvalHistory": history,
                    "updatedAt": now_utc,
                }},
            )
            await self.db.audit_logs.insert_one({
                "action": "REQUEST_REVOKED_DIRECT",
                "approvalId": str(doc["_id"]),
                "employeeId": str(actor_employee_id),
                "approvalType": doc.get("approvalType"),
                "previousStatus": prev_status,
                "reason": reason,
                "timestamp": now_utc,
            })
            return {"status": "REVOKED", "approvalRequired": False}

        rev_req = {
            "status": "PENDING",
            "previousStatus": prev_status,
            "reason": reason,
            "requestedBy": actor_employee_id,
            "requestedAt": now_utc.isoformat(),
        }
        history.append({
            "action": "REVOCATION_REQUESTED",
            "previousStatus": prev_status,
            "actor": actor_employee_id,
            "reason": reason,
            "timestamp": now_utc.isoformat(),
        })
        await self.db.approvals.update_one(
            {"_id": doc["_id"]},
            {"$set": {
                "status": "REVOCATION_PENDING",
                "revocationRequest": rev_req,
                "approvalHistory": history,
                "updatedAt": now_utc,
            }},
        )
        return {"status": "REVOCATION_PENDING", "approvalRequired": True}

    async def decide_revocation(
        self,
        approval_id: str,
        approver_employee_id: str,
        decision: str,
        remarks: str = "",
        is_hr_admin: bool = False,
    ) -> dict:
        decision_upper = decision.strip().upper()
        if decision_upper not in ("APPROVED", "REJECTED"):
            raise HTTPException(status_code=400, detail="Decision must be APPROVED or REJECTED")

        doc = await self.db.approvals.find_one({"_id": _to_oid_or_str(approval_id), "isDeleted": False})
        if not doc:
            raise HTTPException(status_code=404, detail="Approval request not found")
        if doc.get("status") != "REVOCATION_PENDING":
            raise HTTPException(status_code=400, detail="Request is not pending revocation approval")
        if str(doc.get("employeeId")) == str(approver_employee_id):
            raise HTTPException(status_code=403, detail="Employees cannot approve their own revocation")
        if not is_hr_admin and str(doc.get("reportingManagerEmployeeId")) != str(approver_employee_id):
            raise HTTPException(status_code=403, detail="Not authorized to decide this revocation")

        now_utc = datetime.now(timezone.utc)
        rev_req = dict(doc.get("revocationRequest") or {})
        prev_status = rev_req.get("previousStatus", "APPROVED")
        history = list(doc.get("approvalHistory") or [])

        if decision_upper == "REJECTED":
            rev_req["status"] = "REJECTED"
            rev_req["decidedBy"] = approver_employee_id
            rev_req["decidedAt"] = now_utc.isoformat()
            rev_req["remarks"] = remarks
            history.append({
                "action": "REVOCATION_REJECTED",
                "actor": approver_employee_id,
                "remarks": remarks,
                "timestamp": now_utc.isoformat(),
            })
            await self.db.approvals.update_one(
                {"_id": doc["_id"]},
                {"$set": {
                    "status": prev_status,
                    "revocationRequest": rev_req,
                    "approvalHistory": history,
                    "updatedAt": now_utc,
                }},
            )
            return {"status": prev_status, "decision": "REJECTED"}

        # APPROVED revocation
        rev_req["status"] = "APPROVED"
        rev_req["decidedBy"] = approver_employee_id
        rev_req["decidedAt"] = now_utc.isoformat()
        rev_req["remarks"] = remarks
        history.append({
            "action": "REVOCATION_APPROVED",
            "actor": approver_employee_id,
            "remarks": remarks,
            "timestamp": now_utc.isoformat(),
        })
        await self.db.approvals.update_one(
            {"_id": doc["_id"]},
            {"$set": {
                "status": "REVOKED",
                "previousStatus": prev_status,
                "revokedAt": now_utc,
                "revokedBy": approver_employee_id,
                "revocationRequest": rev_req,
                "approvalHistory": history,
                "updatedAt": now_utc,
            }},
        )

        # Idempotent ledger reversal
        if prev_status == "APPROVED" and not doc.get("ledgerReversed"):
            await self._reverse_ledger(doc, now_utc)
            await self.db.approvals.update_one({"_id": doc["_id"]}, {"$set": {"ledgerReversed": True}})

        return {"status": "REVOKED", "decision": "APPROVED"}

    async def _reverse_ledger(self, doc: dict, now_utc: datetime):
        emp_id = str(doc.get("employeeId"))
        atype = doc.get("approvalType")
        rd = doc.get("requestData", {})
        if atype == "Permission":
            dt_str = rd.get("date") or rd.get("fromDate")
            if dt_str and rd.get("fromTime") and rd.get("toTime"):
                f_dt = datetime.strptime(rd["fromTime"][:5], "%H:%M")
                t_dt = datetime.strptime(rd["toTime"][:5], "%H:%M")
                mins = max(0.0, (t_dt - f_dt).total_seconds() / 60.0)
                if mins > 0:
                    await self.db.permission_ledgers.update_one(
                        {"employeeId": emp_id, "month": dt_str[:7]},
                        {"$inc": {"consumedMinutes": -mins}, "$set": {"updatedAt": now_utc}},
                    )
        elif atype == "Leave":
            consumed_days = float(doc.get("consumedLeaveDays") or 0.0)
            leave_type = rd.get("leaveType")
            d_str = rd.get("fromDate") or rd.get("date")
            if consumed_days > 0 and leave_type and d_str:
                year = int(d_str[:4])
                await self.db.leave_ledgers.update_one(
                    {"employeeId": emp_id, "calendarYear": year, "leaveType": leave_type},
                    {"$inc": {"consumed": -consumed_days, "availableBalance": consumed_days}, "$set": {"updatedAt": now_utc}},
                )
