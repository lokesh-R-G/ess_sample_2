# Integration, Concurrency and Fault Injection Results

`backend/app/tests/integration/ess_hrms/test_phase4_reimbursement_transactions.py` is an isolated-only replica-set suite. It requires explicit `ESSHRMS_PHASE4_TEST_MONGODB_URI`, a database beginning `essl_itest_` or `test_phase4_`, rejects `essl_production`, verifies replica-set capability, and scopes cleanup to test claim/employee IDs. It contains two concurrent Manager and Accounts actions.

The suite has NOT RUN: no explicit isolated replica-set URI or transaction-capable Mongo server is available. Mongomock is not used as transaction/concurrency evidence. CON-001..CON-007 and audit/payroll fault injection are BLOCKED. The current integration suite does not yet cover every required race or failure boundary; that coverage remains a prerequisite before claiming concurrency safety.

## V1/V2 route inventory

`backend/app/main.py` registers the active reimbursement policy router at `/api/v2/reimbursement-policy` and the active reimbursement router at `/api/v2/reimbursement`. The front end currently calls V2 reimbursement endpoints. No V1 reimbursement router is registered under the `/api/v1` mount in `main.py`. Legacy `trip_sheet_claim_routes.py`, `cash_voucher_claim_routes.py`, and `reimbursement_ledger_routes.py` contain placeholder POST handlers and are not registered by `main.py`; they were preserved. Repository/model files for `reimbursement_claims` and `employee_reimbursements` remain. This source inventory does not establish that external V1 clients are unused; V1/V2 behavior parity is **PARTIALLY VERIFIED**, and external caller evidence/API parity tests remain outstanding.

Separate legacy tests: `backend/tests/test_reimbursement_versioning.py` passed (1 test, exit 0, 1.05s). `backend/tests/test_reimbursement_stage5.py` did not collect because importing `app.main` requires `apscheduler`, which is absent from `backend/requirements.txt` and the recovered environment. No dependency was added. This stage5 test uses registered V2 endpoints, so it is not V1 parity evidence.
