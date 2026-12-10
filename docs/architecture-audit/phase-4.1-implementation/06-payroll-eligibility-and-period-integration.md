# Payroll Eligibility and Period Integration

`backend/app/payroll/services/payroll_input_builder.py` now selects eligible/included statuses but independently requires cycle match, historical liability company match, current revision equal to both approval revisions, and a present positive `approvedAmount`. It never substitutes `calculatedAmount`. Missing cycle/company/approval data becomes a review issue or exclusion. It uses permanent `employeeId` and carries claim identity forward.

The payroll input builder does not yet assign claims to a cycle. D-12 (Accounts approval cutoff) remains pending; the existing settings do not establish the approved policy. Late approvals/no eligible cycle therefore need end-to-end review issue and Payroll Control coverage. D-13 and D-14 historical company/transferred/terminated payment handling remain pending. Amount is converted to float at the current payroll model boundary; D-17 remains pending.

**Status: PARTIALLY VERIFIED** by source inspection only. No actual payroll calculation or persisted payroll reconciliation test has completed.
