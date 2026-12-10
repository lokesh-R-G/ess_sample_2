# Transaction and Audit Implementation

`ReimbursementService._perform_transaction` uses MongoDB session `with_transaction` in production and fails closed if transaction support is unavailable. The explicit injected runner exists only for service unit tests and is non-transactional. Approval and modification operations use expected status/revision filters and append an audit event with the claim update in the transaction.

`PayrollProcessor` persists run version, payroll version, payroll line items, claim inclusion metadata, and inclusion audit events inside a Mongo transaction. The inclusion event carries claim, employee, company, revision, amount, run/cycle and actor context where available.

No fault-injection suite has executed. Append-only behavior is application-level; Mongo administrators can still modify records. Failure modes (claim update/audit insert ordering, crashes, partial payroll writes, concurrent events) remain **BLOCKED** pending isolated replica-set testing. No database-level immutable audit guarantee is claimed.
