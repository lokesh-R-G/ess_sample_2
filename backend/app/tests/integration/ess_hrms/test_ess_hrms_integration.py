"""
Data-Driven Integration Test Suite for ESS & HRMS.

Executes input-only datasets against an isolated MongoDB snapshot using
the real application pipeline, dynamic policy loader, execution tracer,
and policy-aware validators.
"""
from __future__ import annotations

import uuid
from pathlib import Path
import pytest

from app.tests.integration.ess_hrms.runners.dataset_loader import load_datasets_from_dir, TestDataset
from app.tests.integration.ess_hrms.runners.database_policy_loader import IsolatedDatabaseManager
from app.tests.integration.ess_hrms.runners.application_runner import run_application_pipeline
from app.tests.integration.ess_hrms.runners.output_collector import compare_outputs
from app.tests.integration.ess_hrms.validators.policy_validator import validate_policy_snapshot
from app.tests.integration.ess_hrms.validators.integration_validator import validate_execution_trace
from app.tests.integration.ess_hrms.validators.attendance_validator import validate_attendance_output


BASE_DIR = Path(__file__).parent
DATASETS_DIR = BASE_DIR / "datasets"
REPORTS_DIR = BASE_DIR / "reports"

_DATASETS = load_datasets_from_dir(DATASETS_DIR)


@pytest.mark.parametrize("dataset", _DATASETS, ids=[d.testCaseId for d in _DATASETS])
async def test_ess_hrms_integration_scenario(dataset: TestDataset) -> None:
    run_id = f"{dataset.testCaseId.lower().replace('-', '_')}_{uuid.uuid4().hex[:8]}"
    db_mgr = IsolatedDatabaseManager(test_run_id=run_id)
    try:
        snapshot = await db_mgr.snapshot_for_employee(
            employee_id=dataset.employee.employeeId,
            employee_code=dataset.employee.employeeCode,
            target_date=dataset.date,
        )
        policy_check = validate_policy_snapshot(snapshot)
        assert policy_check.passed, f"[{dataset.testCaseId}] Policy snapshot failed: {policy_check.findings}"

        emp_id = snapshot.employee["employeeId"]
        emp_code = snapshot.employee["employeeCode"]
        machine_id = snapshot.employee.get("machineId")

        run_res = await run_application_pipeline(
            isolated_db=db_mgr.isolated_db,
            dataset=dataset,
            employee_id=emp_id,
            employee_code=emp_code,
            machine_id=machine_id,
        )
        assert not run_res.errors, f"[{dataset.testCaseId}] Pipeline errors: {run_res.errors}"

        trace_check = validate_execution_trace(run_res.trace_summary)
        assert trace_check.passed, (
            f"[{dataset.testCaseId}] Integration trace failed: "
            f"missing={trace_check.missing_components}, failed={trace_check.failed_components}"
        )

        att_check = validate_attendance_output(run_res.persisted_attendance, snapshot)
        assert att_check.status in ("PASS", "UNVERIFIED"), (
            f"[{dataset.testCaseId}] Attendance validation failed: {att_check.findings}"
        )

        _ = compare_outputs(snapshot.original_attendance, run_res.persisted_attendance)
    finally:
        await db_mgr.cleanup()
