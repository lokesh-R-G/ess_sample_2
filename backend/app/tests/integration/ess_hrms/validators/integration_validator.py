"""
Integration Validator: Verifies execution trace completeness.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


REQUIRED_COMPONENTS = [
    ("AttendanceProcessor", "_process_employee_range"),
    ("AttendanceContextResolver", "resolve_context"),
    ("PolicyEngine", "evaluate_attendance"),
]


@dataclass
class IntegrationCheckResult:
    passed: bool
    component_table: list[dict[str, Any]] = field(default_factory=list)
    missing_components: list[str] = field(default_factory=list)
    failed_components: list[str] = field(default_factory=list)


def validate_execution_trace(trace_summary: list[dict[str, Any]]) -> IntegrationCheckResult:
    by_key = {(ev["component"], ev["method"]): ev for ev in trace_summary}
    missing: list[str] = []
    failed: list[str] = []
    table: list[dict[str, Any]] = []

    for comp, method in REQUIRED_COMPONENTS:
        ev = by_key.get((comp, method))
        if not ev or ev["invocation_count"] == 0:
            missing.append(f"{comp}.{method}")
            table.append({
                "component": comp,
                "expected": "Required",
                "actual": "NOT_CALLED",
                "result": "FAIL",
            })
        elif ev["status"] == "FAILED":
            failed.append(f"{comp}.{method}: {ev['exceptions']}")
            table.append({
                "component": comp,
                "expected": "Required",
                "actual": f"FAILED ({ev['invocation_count']}x)",
                "result": "FAIL",
            })
        else:
            table.append({
                "component": comp,
                "expected": "Required",
                "actual": f"EXECUTED ({ev['invocation_count']}x)",
                "result": "PASS",
            })

    return IntegrationCheckResult(
        passed=(len(missing) == 0 and len(failed) == 0),
        component_table=table,
        missing_components=missing,
        failed_components=failed,
    )
