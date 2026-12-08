"""
Data Lifecycle Tracer: Captures Stage 1 through Stage 9 for every test case
and enforces strict layer-by-layer pass/fail/unverified reporting.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional


FAILURE_CATEGORIES = {
    "INPUT_CAPTURE_FAILURE",
    "FRONTEND_MAPPING_FAILURE",
    "API_TRANSMISSION_FAILURE",
    "BACKEND_VALIDATION_FAILURE",
    "DATA_NORMALIZATION_FAILURE",
    "DATABASE_PERSISTENCE_FAILURE",
    "IDENTITY_RESOLUTION_FAILURE",
    "POLICY_RESOLUTION_FAILURE",
    "MISSING_ENGINE_INVOCATION",
    "ENGINE_INTEGRATION_FAILURE",
    "DOWNSTREAM_RESULT_NOT_CONSUMED",
    "LEDGER_INCONSISTENCY",
    "AGGREGATION_INCONSISTENCY",
    "API_RESPONSE_MAPPING_FAILURE",
    "FRONTEND_RENDERING_FAILURE",
    "INSUFFICIENT_EVIDENCE",
}


@dataclass
class LifecycleStageRecord:
    stage_number: int
    stage_name: str
    input_output: str
    result: str  # PASS | FAIL | UNVERIFIED | NOT_RUN | CAPTURED
    failure_category: Optional[str] = None
    source_file: Optional[str] = None
    method: Optional[str] = None
    field_name: Optional[str] = None
    details: dict[str, Any] = field(default_factory=dict)


@dataclass
class LayerVerificationMatrix:
    unit_test_passed: Optional[bool] = None
    service_integration_passed: Optional[bool] = None
    api_integration_passed: Optional[bool] = None
    database_persistence_passed: Optional[bool] = None
    full_workflow_passed: Optional[bool] = None
    frontend_browser_verification_passed: Optional[bool] = None
    independent_policy_validation_passed: Optional[bool] = None


class LifecycleTracer:
    def __init__(self, test_case_id: str) -> None:
        self.test_case_id = test_case_id
        self.stages: list[LifecycleStageRecord] = []
        self.layers = LayerVerificationMatrix()

    def record_stage(
        self,
        stage_number: int,
        stage_name: str,
        input_output: str,
        result: str,
        failure_category: Optional[str] = None,
        source_file: Optional[str] = None,
        method: Optional[str] = None,
        field_name: Optional[str] = None,
        details: Optional[dict[str, Any]] = None,
    ) -> None:
        if failure_category and failure_category not in FAILURE_CATEGORIES:
            raise ValueError(f"Unknown failure_category: {failure_category}")
        self.stages.append(
            LifecycleStageRecord(
                stage_number=stage_number,
                stage_name=stage_name,
                input_output=input_output,
                result=result,
                failure_category=failure_category,
                source_file=source_file,
                method=method,
                field_name=field_name,
                details=details or {},
            )
        )

    def to_markdown_table(self) -> str:
        lines = [
            f"### Data Lifecycle Report: `{self.test_case_id}`",
            "",
            "| Stage | Input/Output | Result | Failure Category |",
            "|---|---|---|---|",
        ]
        for s in self.stages:
            fc = s.failure_category or "-"
            lines.append(f"| {s.stage_number}. {s.stage_name} | {s.input_output} | {s.result} | {fc} |")
        lines.append("")
        lines.append("**Layer Verification Matrix:**")
        lines.append(f"- Service integration passed: `{self.layers.service_integration_passed}`")
        lines.append(f"- API integration passed: `{self.layers.api_integration_passed}`")
        lines.append(f"- Database persistence passed: `{self.layers.database_persistence_passed}`")
        lines.append(f"- Full workflow passed: `{self.layers.full_workflow_passed}`")
        lines.append(f"- Frontend browser verification passed: `{self.layers.frontend_browser_verification_passed}`")
        lines.append(f"- Independent policy validation passed: `{self.layers.independent_policy_validation_passed}`")
        lines.append("")
        return "\n".join(lines)
