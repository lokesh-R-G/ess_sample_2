# Concurrency and Idempotency

**Status:** BLOCKED for execution; source shows unsafe update patterns.

No isolated real MongoDB was exercised. Service methods read/check, then update by id/claimId only, without expected prior status in predicate or matched-count check (`reimbursement_service.py:103-125,145-167`). Two workers can both observe the old state, overwrite each other's outcome and append duplicate/contradictory audit events (DEF-003).

Accounts modification inserts audit before claim update in separate operations (`router.py:99-100`). Payroll persists payroll, then line items, then updates reimbursement status (`payroll_processor.py:280-334`); no transaction, conditional claim consumption, or unique settlement key is visible. Concurrent workers may consume the same eligible claim (DEF-004).

CON-001 through CON-007 are BLOCKED/NOT RUN. Focused tests use mongomock and sequential calls and could not launch. Follow-up requires isolated replica-set MongoDB with controlled interleavings, stale-request conflict assertions, and exactly one settlement/event.
