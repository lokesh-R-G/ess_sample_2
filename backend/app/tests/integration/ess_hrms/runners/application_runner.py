"""
Layer C: Actual Application Pipeline Runner.

Feeds input-only datasets into the real AttendanceProcessor / AttendanceContextResolver /
PolicyEngine pipeline against the isolated test database.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any, Optional
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.attendance_v2.services.attendance_processor import AttendanceProcessor
from app.services.policy_engine import PolicyEngine
from app.tests.integration.ess_hrms.runners.dataset_loader import TestDataset
from app.tests.integration.ess_hrms.runners.execution_tracer import ExecutionTracer


@dataclass
class ApplicationRunResult:
    test_case_id: str
    created_count: int = 0
    updated_count: int = 0
    persisted_attendance: Optional[dict[str, Any]] = None
    persisted_permission_ledger: Optional[dict[str, Any]] = None
    trace_summary: list[dict[str, Any]] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


async def seed_dataset_inputs(
    db: AsyncIOMotorDatabase,
    dataset: TestDataset,
    employee_id: str,
    employee_code: str,
    machine_id: Optional[str],
) -> None:
    """Insert only the dataset's input events into the isolated database."""
    if dataset.attendanceLogs:
        log_docs = []
        for log in dataset.attendanceLogs:
            ts = datetime.fromisoformat(log.timestamp)
            log_docs.append({
                "employeeId": employee_id,
                "employeeCode": employee_code,
                "empId": employee_code,
                "machineId": machine_id or employee_code,
                "timestamp": ts,
                "logDate": ts.date().isoformat(),
                "type": log.type,
                "direction": log.type,
                "source": log.source,
            })
        await db.attendance_logs.insert_many(log_docs)

    if dataset.leaveRequests:
        leave_docs = []
        for lr in dataset.leaveRequests:
            leave_docs.append({
                "employeeId": employee_id,
                "employeeCode": employee_code,
                "leaveType": lr.leaveType,
                "fromDate": lr.fromDate,
                "toDate": lr.toDate,
                "status": lr.status,
                "isHalfDay": lr.isHalfDay,
                "halfDaySession": lr.halfDaySession,
                "reason": lr.reason,
            })
        await db.leave_requests.insert_many(leave_docs)

    if dataset.permissionRequests:
        perm_docs = []
        for pr in dataset.permissionRequests:
            perm_docs.append({
                "employeeId": employee_id,
                "employeeCode": employee_code,
                "date": pr.date,
                "fromTime": pr.fromTime,
                "toTime": pr.toTime,
                "status": pr.status,
                "reason": pr.reason,
            })
        await db.permission_requests.insert_many(perm_docs)

    if dataset.onDutyRequests:
        od_docs = []
        for od in dataset.onDutyRequests:
            od_docs.append({
                "employeeId": employee_id,
                "employeeCode": employee_code,
                "date": od.date,
                "fromTime": od.fromTime,
                "toTime": od.toTime,
                "isFullDay": od.isFullDay,
                "status": od.status,
                "reason": od.reason,
            })
        await db.on_duty_requests.insert_many(od_docs)


async def run_application_pipeline(
    isolated_db: AsyncIOMotorDatabase,
    dataset: TestDataset,
    employee_id: str,
    employee_code: str,
    machine_id: Optional[str] = None,
) -> ApplicationRunResult:
    result = ApplicationRunResult(test_case_id=dataset.testCaseId)

    await seed_dataset_inputs(isolated_db, dataset, employee_id, employee_code, machine_id)

    processor = AttendanceProcessor(isolated_db)
    tracer = ExecutionTracer()

    # Attach non-invasive tracers to the real pipeline components
    tracer.wrap_method(processor, "_process_employee_range", "AttendanceProcessor")
    tracer.wrap_method(processor.context_resolver, "resolve_context", "AttendanceContextResolver")
    tracer.wrap_method(processor.context_resolver, "resolve_today_schedule", "WeeklyOffResolver")

    orig_eval = PolicyEngine.evaluate_attendance
    tracer.register_expected("PolicyEngine", "evaluate_attendance")

    def traced_eval(self_engine: PolicyEngine) -> Any:
        ev = tracer.events["PolicyEngine.evaluate_attendance"]
        ev.invocation_count += 1
        try:
            out = orig_eval(self_engine)
            ev.status = "EXECUTED"
            ev.outputs.append({k: out.get(k) for k in ("status", "lateMinutes", "lopDays", "workingHours") if isinstance(out, dict) and k in out})
            return out
        except Exception as exc:
            ev.status = "FAILED"
            ev.exceptions.append(f"{type(exc).__name__}: {exc}")
            raise

    PolicyEngine.evaluate_attendance = traced_eval  # type: ignore[method-assign]
    try:
        from_d = date.fromisoformat(dataset.date)
        to_d = date.fromisoformat(dataset.endDate) if dataset.endDate else from_d
        created, updated = await processor._process_employee_range(
            employee_id=employee_id,
            employee_code=employee_code,
            from_date=from_d,
            to_date=to_d,
            force=True,
            machine_id=machine_id,
        )
        result.created_count = created
        result.updated_count = updated
    except Exception as exc:
        result.errors.append(f"{type(exc).__name__}: {exc}")
    finally:
        PolicyEngine.evaluate_attendance = orig_eval  # type: ignore[method-assign]

    result.persisted_attendance = await isolated_db.attendance.find_one(
        {"empId": employee_code, "date": dataset.date}
    )
    result.persisted_permission_ledger = await isolated_db.permission_ledgers.find_one(
        {"employeeId": employee_id, "month": dataset.date[:7]}
    )
    result.trace_summary = tracer.summary()
    return result
