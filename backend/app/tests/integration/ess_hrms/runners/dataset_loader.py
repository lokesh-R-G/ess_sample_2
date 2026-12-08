"""
Layer A: Input-only dataset loader for ESS & HRMS integration testing.

Strictly enforces that datasets describe ONLY input events and test context,
with zero hardcoded policy thresholds, expected calculations, or business rules.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Literal, Optional
from pydantic import BaseModel, Field, model_validator


FORBIDDEN_DATASET_KEYS = {
    "expectedLop",
    "expected_lop",
    "expectedStatus",
    "expected_status",
    "expectedLateMinutes",
    "expected_late_minutes",
    "expectedPermissionConsumption",
    "expected_permission_consumption",
    "expectedLeaveBalance",
    "expected_leave_balance",
    "expectedWorkingHours",
    "expected_working_hours",
    "shiftDuration",
    "gracePeriod",
    "policyThresholds",
}


class EmployeeRef(BaseModel):
    employeeId: Optional[str] = None
    employeeCode: Optional[str] = None

    @model_validator(mode="after")
    def check_at_least_one(self) -> "EmployeeRef":
        if not self.employeeId and not self.employeeCode:
            raise ValueError("EmployeeRef must provide employeeId or employeeCode")
        return self


class AttendanceLogInput(BaseModel):
    timestamp: str
    type: Literal["IN", "OUT"]
    deviceId: Optional[str] = None
    source: str = "INTEGRATION_TEST"


class LeaveRequestInput(BaseModel):
    leaveType: str
    fromDate: str
    toDate: str
    status: Literal["PENDING", "APPROVED", "REJECTED", "REVOKED"] = "APPROVED"
    isHalfDay: bool = False
    halfDaySession: Optional[Literal["FIRST_HALF", "SECOND_HALF"]] = None
    reason: Optional[str] = None


class PermissionRequestInput(BaseModel):
    date: str
    fromTime: str
    toTime: str
    status: Literal["PENDING", "APPROVED", "REJECTED", "REVOKED"] = "APPROVED"
    reason: Optional[str] = None


class OnDutyRequestInput(BaseModel):
    date: str
    fromTime: Optional[str] = None
    toTime: Optional[str] = None
    isFullDay: bool = True
    status: Literal["PENDING", "APPROVED", "REJECTED", "REVOKED"] = "APPROVED"
    reason: Optional[str] = None


class ManualAttendanceInput(BaseModel):
    date: str
    inTime: Optional[str] = None
    outTime: Optional[str] = None
    manualOverrideType: Optional[str] = None
    reason: Optional[str] = None


class UserRequestInput(BaseModel):
    type: Literal["PERMISSION", "LEAVE", "ONDUTY", "REVOCATION", "ATTENDANCE"]
    date: Optional[str] = None
    fromDate: Optional[str] = None
    toDate: Optional[str] = None
    fromTime: Optional[str] = None
    toTime: Optional[str] = None
    timezone: Optional[str] = None
    leaveType: Optional[str] = None
    isHalfDay: Optional[bool] = None
    halfDaySession: Optional[Literal["FIRST_HALF", "SECOND_HALF"]] = None
    isFullDay: Optional[bool] = None
    reason: Optional[str] = None
    targetRequestType: Optional[str] = None


class TestDataset(BaseModel):
    testCaseId: str
    category: str = "general"
    description: str
    employee: EmployeeRef
    date: str
    endDate: Optional[str] = None
    request: Optional[UserRequestInput] = None
    attendanceLogs: list[AttendanceLogInput] = Field(default_factory=list)
    leaveRequests: list[LeaveRequestInput] = Field(default_factory=list)
    permissionRequests: list[PermissionRequestInput] = Field(default_factory=list)
    onDutyRequests: list[OnDutyRequestInput] = Field(default_factory=list)
    manualAttendanceEntries: list[ManualAttendanceInput] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)

    @model_validator(mode="before")
    @classmethod
    def reject_forbidden_keys(cls, data: Any) -> Any:
        if isinstance(data, dict):
            found = FORBIDDEN_DATASET_KEYS.intersection(data.keys())
            if found:
                raise ValueError(
                    f"Dataset must be input-only; forbidden policy/expected keys found: {sorted(found)}"
                )
        return data


def load_dataset(path: str | Path) -> TestDataset:
    p = Path(path)
    raw = json.loads(p.read_text(encoding="utf-8"))
    return TestDataset.model_validate(raw)


def load_datasets_from_dir(directory: str | Path) -> list[TestDataset]:
    root = Path(directory)
    datasets: list[TestDataset] = []
    if not root.exists():
        return datasets
    for json_file in sorted(root.rglob("*.json")):
        datasets.append(load_dataset(json_file))
    return datasets
