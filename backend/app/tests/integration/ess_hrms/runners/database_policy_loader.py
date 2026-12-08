"""
Layer B: Isolated Database Snapshot & Dynamic Policy Loader.

Reads policy, configuration, and minimal employee context from the configured
source database (read-only), snapshots it into an isolated test database,
and dynamically loads applicable policies without hardcoding defaults.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Optional
from bson import ObjectId
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.db.mongo import _get_client, get_database


POLICY_AND_CONFIG_COLLECTIONS = [
    "shifts",
    "attendance_policies",
    "weekly_off_policies",
    "holiday_calendars",
    "holiday_dates",
    "leave_policies",
    "attendance_settings",
    "payroll_settings",
    "special_days",
    "sudden_holidays",
    "shift_overrides",
    "companies",
    "branches",
]


@dataclass
class PolicySnapshot:
    source_db_name: str
    isolated_db_name: str
    snapshot_timestamp: str
    employee: Optional[dict[str, Any]] = None
    employment: Optional[dict[str, Any]] = None
    shift: Optional[dict[str, Any]] = None
    attendance_policy: Optional[dict[str, Any]] = None
    weekly_off_policy: Optional[dict[str, Any]] = None
    holiday_calendar: Optional[dict[str, Any]] = None
    holiday_dates: list[dict[str, Any]] = field(default_factory=list)
    leave_policies: list[dict[str, Any]] = field(default_factory=list)
    permission_ledger: Optional[dict[str, Any]] = None
    original_attendance: Optional[dict[str, Any]] = None
    policy_anomalies: list[str] = field(default_factory=list)
    selection_trace: dict[str, Any] = field(default_factory=dict)


class IsolatedDatabaseManager:
    """Creates and cleans up an isolated MongoDB database for safe test execution."""

    def __init__(self, test_run_id: str) -> None:
        self.source_db: AsyncIOMotorDatabase = get_database()
        self.client = _get_client()
        if self.client is None:
            raise RuntimeError("MongoDB client is not initialized")
        self.isolated_db_name = f"essl_itest_{test_run_id}"
        self.isolated_db: AsyncIOMotorDatabase = self.client[self.isolated_db_name]
        self.snapshot_timestamp = datetime.now(timezone.utc).isoformat()

    async def snapshot_for_employee(
        self,
        employee_id: Optional[str],
        employee_code: Optional[str],
        target_date: str,
    ) -> PolicySnapshot:
        snapshot = PolicySnapshot(
            source_db_name=self.source_db.name,
            isolated_db_name=self.isolated_db_name,
            snapshot_timestamp=self.snapshot_timestamp,
        )

        existing_cols = set(await self.source_db.list_collection_names())

        # 1. Copy policy & config collections (read-only from source)
        for col_name in POLICY_AND_CONFIG_COLLECTIONS:
            if col_name not in existing_cols:
                continue
            docs = await self.source_db[col_name].find({}).to_list(length=5000)
            if docs:
                await self.isolated_db[col_name].insert_many(docs)

        # 2. Resolve & copy target employee
        emp_query: dict[str, Any] = {"deletedAt": None}
        if employee_id:
            emp_query["employeeId"] = employee_id
        elif employee_code:
            emp_query["employeeCode"] = employee_code

        emp_doc = await self.source_db.employees.find_one(emp_query)
        if not emp_doc and employee_code:
            emp_doc = await self.source_db.employees.find_one(
                {"employeeCode": employee_code, "deletedAt": None}
            )
        if not emp_doc:
            snapshot.policy_anomalies.append(
                f"Employee not found in source DB (employeeId={employee_id}, employeeCode={employee_code})"
            )
            return snapshot

        snapshot.employee = emp_doc
        await self.isolated_db.employees.insert_one(emp_doc)
        resolved_emp_id = emp_doc.get("employeeId")
        resolved_emp_code = emp_doc.get("employeeCode")

        # 3. Copy employment history
        emp_histories = await self.source_db.employee_employment_histories.find(
            {"employeeId": resolved_emp_id, "deletedAt": None}
        ).to_list(length=100)
        if emp_histories:
            await self.isolated_db.employee_employment_histories.insert_many(emp_histories)
            current_emp = next((h for h in emp_histories if h.get("isCurrent")), emp_histories[0])
            snapshot.employment = current_emp
        else:
            snapshot.policy_anomalies.append(f"No employment history found for employeeId={resolved_emp_id}")

        # 4. Copy existing ledgers & requests for context
        month_str = target_date[:7]
        for col_name, query in [
            ("permission_ledgers", {"employeeId": resolved_emp_id, "month": month_str}),
            ("leave_ledgers", {"employeeId": resolved_emp_id}),
            ("leave_requests", {"employeeId": resolved_emp_id}),
            ("permission_requests", {"employeeId": resolved_emp_id}),
            ("on_duty_requests", {"employeeId": resolved_emp_id}),
        ]:
            if col_name in existing_cols:
                docs = await self.source_db[col_name].find(query).to_list(length=500)
                if docs:
                    await self.isolated_db[col_name].insert_many(docs)
                    if col_name == "permission_ledgers":
                        snapshot.permission_ledger = docs[0]

        # 5. Capture original persisted attendance (if any) for comparison, without copying it as fresh
        if "attendance" in existing_cols and resolved_emp_code:
            orig_att = await self.source_db.attendance.find_one(
                {"empId": resolved_emp_code, "date": target_date}
            )
            snapshot.original_attendance = orig_att

        # 6. Dynamically inspect selected shift & policies
        def _id_or_obj(val: Any) -> list[Any]:
            candidates = [val]
            if isinstance(val, str) and ObjectId.is_valid(val):
                candidates.append(ObjectId(val))
            return candidates

        if snapshot.employment:
            shift_id = snapshot.employment.get("shiftId")
            if shift_id:
                shift_doc = await self.isolated_db.shifts.find_one(
                    {"$or": [{"_id": {"$in": _id_or_obj(shift_id)}}, {"shiftId": shift_id}]}
                )
                snapshot.shift = shift_doc
                if not shift_doc:
                    snapshot.policy_anomalies.append(f"Assigned shiftId={shift_id} not found in shifts collection")
                elif shift_doc.get("isActive") is False:
                    snapshot.policy_anomalies.append(f"Assigned shiftId={shift_id} is inactive")
                else:
                    att_pol_id = shift_doc.get("attendancePolicyId")
                    if att_pol_id:
                        snapshot.attendance_policy = await self.isolated_db.attendance_policies.find_one(
                            {"_id": {"$in": _id_or_obj(att_pol_id)}}
                        )
                    else:
                        snapshot.policy_anomalies.append(f"Shift {shift_id} has no attendancePolicyId")

                    wo_pol_id = shift_doc.get("weeklyOffPolicyId")
                    if wo_pol_id:
                        snapshot.weekly_off_policy = await self.isolated_db.weekly_off_policies.find_one(
                            {"_id": {"$in": _id_or_obj(wo_pol_id)}}
                        )
            else:
                snapshot.policy_anomalies.append("Employment record has no shiftId assigned")

        snapshot.selection_trace = {
            "employeeId": resolved_emp_id,
            "employeeCode": resolved_emp_code,
            "companyId": snapshot.employment.get("companyId") if snapshot.employment else None,
            "branchId": snapshot.employment.get("branchId") if snapshot.employment else None,
            "shiftId": snapshot.employment.get("shiftId") if snapshot.employment else None,
            "attendancePolicyId": snapshot.attendance_policy.get("_id") if snapshot.attendance_policy else None,
            "weeklyOffPolicyId": snapshot.weekly_off_policy.get("_id") if snapshot.weekly_off_policy else None,
        }
        return snapshot

    async def cleanup(self) -> None:
        """Drop the isolated test database."""
        if self.client is not None:
            await self.client.drop_database(self.isolated_db_name)
