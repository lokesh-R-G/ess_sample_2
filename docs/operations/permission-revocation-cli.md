# Permission Revocation CLI (`scripts/revoke_permissions.py`)

## Overview
Standalone CLI to safely preview and revoke employee `Permission` requests by `employeeCode` and either `--month`/`--year` or `--date DD/MM/YYYY`.

## Commands
- **Preview (default dry-run):**
  ```bash
  python scripts/revoke_permissions.py --employee-code 1089 --month 11 --year 2026
  python scripts/revoke_permissions.py --employee-code 1089 --date 19/11/2026
  ```
- **Execute revocation:**
  ```bash
  python scripts/revoke_permissions.py --employee-code 1089 --month 11 --year 2026 --execute --reason "Incorrect AM/PM time submitted; permission revoked for correction"
  ```
- **Optional flags:** `--include-pending`, `--recalculate-attendance`, `--actor <id>`.

## Safety Controls
- Defaults to `--dry-run` (zero writes).
- Resolves `employees` with `isCurrent: true` and aborts on missing or multiple current records.
- Requires `--reason` and interactive employee-code confirmation before writing.
- Preserves `approvalHistory`, `previousStatus`, `revokedAt`, `revokedBy`, `revocationReason`, and creates an `audit_logs` entry.
- Reverses `permission_ledgers.consumedMinutes` idempotently (`ledgerReversed: true`).
