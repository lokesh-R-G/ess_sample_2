# ESS & HRMS Data-Driven Integration Testing Framework

## Architecture (3-Layer)

1. **Layer A — Input-Only Datasets (`datasets/`)**
   - `runners/dataset_loader.py` loads JSON scenarios into `TestDataset` models.
   - Strictly rejects any expected outputs or hardcoded policy thresholds (`expectedLop`, `expectedStatus`, `gracePeriod`, `shiftDuration`, etc.).
2. **Layer B — Isolated DB Snapshot & Dynamic Policy Loader (`runners/database_policy_loader.py`)**
   - Reads from the configured source database (`essl_production`) in read-only mode.
   - Snapshots policy/config collections and target employee context into an isolated database (`essl_itest_<run_id>`), then drops it on cleanup.
   - Dynamically resolves `shift`, `attendance_policy`, and `weekly_off_policy` without hardcoded defaults.
3. **Layer C — Actual Application Execution & Tracing (`runners/application_runner.py`, `runners/execution_tracer.py`)**
   - Seeds only the dataset's input events into the isolated DB.
   - Executes `AttendanceProcessor._process_employee_range` -> `AttendanceContextResolver.resolve_context` -> `PolicyEngine.evaluate_attendance`.
   - Non-invasively traces component invocations, counts, outputs, and exceptions.

## Validators & Output Comparison

- `validators/policy_validator.py`: Flags missing, inactive, or unassigned shifts/policies.
- `validators/integration_validator.py`: Verifies required pipeline components executed without errors.
- `validators/attendance_validator.py`: Independently validates persisted attendance against the dynamically loaded policy (or marks `UNVERIFIED` if policy is absent).
- `runners/output_collector.py`: Compares original persisted records (if any) with isolated replay output.

## Running the Tests

From `c:\ess\ess_sample_2\backend`:

```powershell
.\.venv\Scripts\python.exe -m pytest app/tests/integration/ess_hrms/test_ess_hrms_integration.py -v
```
