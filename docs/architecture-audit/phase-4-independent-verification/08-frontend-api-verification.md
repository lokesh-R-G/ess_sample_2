# Frontend and API Verification

**Status:** PARTIALLY VERIFIED; production build inconclusive, browser workflows NOT RUN.

`src/services/reimbursement.api.ts` requests `/v2/reimbursement/...`; `main.py:166` mounts router under `/api/v2/reimbursement`, with shared `api` client responsible for `/api` prefix. Methods align for submit, self list, Manager queue/action, Accounts queue/action and modification. Employee/admin pages call these APIs and refresh after successful actions; frontend visibility is not backend authorization.

Backend issues include missing COMPANY context for Accounts queue, amount-field mismatch, and no explicit conflict response path. UI handling of 401/403/404/conflict has not been verified. Attachment API callers exist in UI; route inventory should verify their implementation.

`npm run build` started but emitted no output beyond outdated `caniuse-lite` warning; no node/npm process was visible. The stuck session was interrupted and returned exit code 1, so build result is inconclusive (not successful). TypeScript-only compile and browser workflows NOT RUN.
