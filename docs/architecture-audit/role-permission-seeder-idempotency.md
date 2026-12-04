# Role-Permission Seeder Idempotency Audit

## 1. Root Cause
In `backend/app/role/engine/seed_roles.py`, `seed_roles_and_mappings` previously:
1. Hardcoded `"version": 1` when inserting a missing `role_permissions` mapping and its corresponding `role_permission_history` record.
2. When `manager` + `leave.approve` and `manager` + `reimbursement.approve` were re-added to `ROLE_PERMISSION_MATRIX["manager"]` after having been previously seeded at `version: 1` (on `2026-08-27`) and later removed from `role_permissions`, `role_permission_history` still retained the `version: 1` audit records.
3. Attempting to insert `version: 1` again into `role_permission_history` violated the unique compound index `roleId_1_permissionId_1_version_1` (`DuplicateKeyError: E11000`).

## 2. Existing History & Partial Execution Findings (`essl_production_restore_test`)
- **Database**: `essl_production_restore_test` on `cluster0.cctzxcn.mongodb.net`
- **Unique Index**: `roleId_1_permissionId_1_version_1` on `role_permission_history` (preserved intact)
- **Partial Execution**: The prior failed run had already inserted `manager` + `leave.approve` (`scopes: ['TEAM'], version: 1`) into `role_permissions` before crashing on `role_permission_history.insert_one`.

## 3. Code Changes (`backend/app/role/engine/seed_roles.py`)
- Added `_get_next_history_version(db, role_id, perm_id)` which queries `role_permission_history` sorted by `version: -1` to compute `latest_version + 1` (or `1` if no history exists).
- When inserting a new `role_permissions` mapping, both `mapping_doc` and `history_doc` use `next_version` instead of hardcoded `1`.
- When updating an existing `role_permissions` mapping (only when `set(existing_scopes) != set(scopes)` or `not existing.get("isActive", True)`), `next_version` is computed as `max(await _get_next_history_version(...), int(existing.get("version", 1)) + 1)` and both `role_permissions` and `role_permission_history` are updated together.
- When existing scopes and `isActive` already match `ROLE_PERMISSION_MATRIX`, no database writes or history entries are created.

## 4. Tests and Results
- Added `backend/app/tests/test_role_permission_seeder_idempotency.py` covering:
  - First seed (`A`) and idempotent second seed (`B`)
  - Actual permission scope change creating `version: 2` (`C`)
  - Existing `v1` history + partial execution safety (`D` & `E`)
- Ran `python -m pytest app/tests/test_role_permission_seeder_idempotency.py app/tests/test_manager_team_approvals.py -v`: **10 passed**.

## 5. Staging Bootstrap Result
- Executed `python scripts/seed_bootstrap.py` against `essl_production_restore_test`:
  - `Permissions seed result: {'created': 0, 'updated': 0, 'conflicts': []}`
  - `Roles seed result: {'created_roles': 0, 'created_mappings': 0, 'added_history': 0, 'conflicts': []}`
  - Exit code: `0` (no `DuplicateKeyError`, no ESSL sync triggered).
