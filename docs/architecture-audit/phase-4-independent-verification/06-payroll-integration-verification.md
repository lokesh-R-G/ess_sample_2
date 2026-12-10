# Payroll Integration Verification

**Status:** FAILED by source inspection for approved-amount consumption; end-to-end payroll not executable.

`PayrollInputBuilder.build` selects employeeId + `PAYROLL_ELIGIBLE` + deletedAt null (`payroll_input_builder.py:185-193`) and sums `calculatedAmount` at line 280. Accounts approval stores `approvedAmount` (`reimbursement_service.py:153-164`). `PayrollProcessor.process_employee` also creates reimbursement line items using `calculatedAmount` (`payroll_processor.py:303-310`). A claim with calculated 500 and approved 350 therefore contributes 500 in current source (DEF-002).

The selection query does not constrain company or payroll period/trip date. Processor persists payroll and line items before changing claim status to `PAYROLL_INCLUDED`, with no conditional expected-status update. Draft recalculation versions payroll but no settlement idempotency mechanism is visible. Finalized payroll protection/correction behavior is not verified. No payroll input, calculation, payslip, export, duplicate-worker or subsequent-cycle test ran.
