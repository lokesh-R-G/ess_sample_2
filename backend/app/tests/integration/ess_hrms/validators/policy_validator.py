"""
Policy Validator: Verifies that required policies were dynamically resolved
from the database without missing, inactive, or ambiguous configurations.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from app.tests.integration.ess_hrms.runners.database_policy_loader import PolicySnapshot


@dataclass
class ValidationResult:
    passed: bool
    status: str  # PASS | FAIL | UNVERIFIED
    findings: list[str] = field(default_factory=list)


def validate_policy_snapshot(snapshot: PolicySnapshot) -> ValidationResult:
    if snapshot.policy_anomalies:
        return ValidationResult(
            passed=False,
            status="FAIL",
            findings=list(snapshot.policy_anomalies),
        )
    if not snapshot.employee or not snapshot.employment:
        return ValidationResult(
            passed=False,
            status="FAIL",
            findings=["Missing employee or employment record in snapshot"],
        )
    if not snapshot.shift:
        return ValidationResult(
            passed=False,
            status="FAIL",
            findings=["No effective shift resolved for employee"],
        )
    return ValidationResult(passed=True, status="PASS", findings=[])
