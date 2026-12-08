"""
Identifier Lineage Auditor: Tracks permanent employeeId, employeeCode, empId,
MongoDB _id, companyId, branchId, requestId, and approvalId across layers.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional


@dataclass
class IdentifierLineageReport:
    test_case_id: str
    passed: bool
    lineage: dict[str, dict[str, Any]] = field(default_factory=dict)
    mismatches: list[str] = field(default_factory=list)


def audit_identifier_lineage(
    test_case_id: str,
    input_emp_id: Optional[str],
    input_emp_code: Optional[str],
    snapshot_emp: Optional[dict[str, Any]],
    snapshot_employment: Optional[dict[str, Any]],
    persisted_attendance: Optional[dict[str, Any]],
) -> IdentifierLineageReport:
    mismatches: list[str] = []
    lineage: dict[str, dict[str, Any]] = {
        "input": {"employeeId": input_emp_id, "employeeCode": input_emp_code},
        "snapshot_employee": {
            "employeeId": snapshot_emp.get("employeeId") if snapshot_emp else None,
            "employeeCode": snapshot_emp.get("employeeCode") if snapshot_emp else None,
            "_id": str(snapshot_emp.get("_id")) if snapshot_emp and snapshot_emp.get("_id") else None,
        },
        "snapshot_employment": {
            "employeeId": snapshot_employment.get("employeeId") if snapshot_employment else None,
            "companyId": snapshot_employment.get("companyId") if snapshot_employment else None,
            "branchId": snapshot_employment.get("branchId") if snapshot_employment else None,
            "isCurrent": snapshot_employment.get("isCurrent") if snapshot_employment else None,
        },
        "persisted_attendance": {
            "employeeId": persisted_attendance.get("employeeId") if persisted_attendance else None,
            "employeeCode": persisted_attendance.get("employeeCode") if persisted_attendance else None,
            "empId": persisted_attendance.get("empId") if persisted_attendance else None,
            "_id": str(persisted_attendance.get("_id")) if persisted_attendance and persisted_attendance.get("_id") else None,
        },
    }

    if snapshot_emp and snapshot_employment:
        if snapshot_emp.get("employeeId") != snapshot_employment.get("employeeId"):
            mismatches.append("employeeId mismatch between employees and employee_employment_histories")
        if snapshot_employment.get("isCurrent") is not True:
            mismatches.append("Selected employment record is not isCurrent=True")

    if snapshot_emp and persisted_attendance:
        if persisted_attendance.get("employeeId") != snapshot_emp.get("employeeId"):
            mismatches.append("employeeId mismatch in persisted attendance")
        if persisted_attendance.get("empId") != snapshot_emp.get("employeeCode"):
            mismatches.append("empId in persisted attendance does not match employeeCode")

    return IdentifierLineageReport(
        test_case_id=test_case_id,
        passed=len(mismatches) == 0,
        lineage=lineage,
        mismatches=mismatches,
    )
