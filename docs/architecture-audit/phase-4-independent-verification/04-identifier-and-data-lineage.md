# Identifier and Data Lineage

**Status:** PARTIALLY VERIFIED.

Creation in `reimbursement_service.py:41-73` generates one UUID and writes it as both `id` and `claimId`, with employeeId/companyId and embedded tripSheet claimId. Self retrieval filters employeeId; Manager/Accounts service action prefers claimId then id for audit. UI action methods pass claimId. Router RBAC context only queries claimId; service action/modification use `$or` on id/claimId.

Payroll builder converts Mongo `_id` to string, preview snapshot stores Mongo `_id`, and processor uses `_id` to create `reimb_<ObjectId>` component IDs and mark claims included. The business claimId is not carried into the processor snapshot/line item in inspected code.

Compatibility `$or` can be ambiguous if one record's `id` equals another record's `claimId`; no uniqueness constraint or conflict-data test was established. This is a suspected risk, not a confirmed defect. No database data was queried and no tests ran. Reproduction requires isolated conflicting records and direct resolution assertions.
