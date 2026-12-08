"""
Independent Policy-Aware Attendance Validator.

Validates persisted attendance output against the dynamically loaded
database policy configuration (never against hardcoded thresholds).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional
from app.tests.integration.ess_hrms.runners.database_policy_loader import PolicySnapshot


@dataclass
class AttendanceValidationResult:
    status: str  # PASS | FAIL | UNVERIFIED
    findings: list[str] = field(default_factory=list)


def validate_attendance_output(
    persisted: Optional[dict[str, Any]],
    snapshot: PolicySnapshot,
) -> AttendanceValidationResult:
    if not persisted:
        return AttendanceValidationResult(
            status="FAIL",
            findings=["No attendance record was persisted by the pipeline"],
        )

    if not snapshot.attendance_policy:
        return AttendanceValidationResult(
            status="UNVERIFIED",
            findings=["Cannot independently verify: attendance_policy not resolved in snapshot"],
        )

    findings: list[str] = []
    att_status = persisted.get("status")
    if not att_status:
        findings.append("Persisted attendance record is missing 'status'")

    # Dynamic check: if workingHours is present and policy defines fullDayHours, check consistency
    full_day_hours = snapshot.attendance_policy.get("fullDayHours") or snapshot.attendance_policy.get("minFullDayHours")
    working_hours = persisted.get("workingHours")
    if full_day_hours is not None and working_hours is not None:
        if att_status == "PRESENT" and working_hours < full_day_hours and not persisted.get("isManualOverride"):
            # Only flag if no approved permission/OD/leave explains it
            if not persisted.get("permissionMinutes") and not persisted.get("odMinutes"):
                findings.append(
                    f"Status is PRESENT with workingHours={working_hours} < policy fullDayHours={full_day_hours}"
                )

    if findings:
        return AttendanceValidationResult(status="FAIL", findings=findings)
    return AttendanceValidationResult(status="PASS", findings=[])
