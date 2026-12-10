"""Fail-closed resolution of reimbursement business identifiers."""

from typing import Any


class ClaimIdentityError(ValueError):
    """A public reimbursement identifier is missing or ambiguous."""

    def __init__(self, message: str, status_code: int = 404):
        super().__init__(message)
        self.status_code = status_code


async def resolve_claim_by_id(db: Any, claim_id: str, session: Any = None) -> dict:
    """Resolve canonical claimId and legacy id aliases to exactly one claim.

    `_id` is intentionally not considered a public identifier. Ambiguous aliases
    are surfaced as conflicts instead of choosing whichever document MongoDB
    returns first.
    """
    if not claim_id or not claim_id.strip():
        raise ClaimIdentityError("Reimbursement claim identifier is required", 404)

    query_options = {"session": session} if session is not None else {}
    cursor = db.reimbursement_claims.find(
        {"$or": [{"claimId": claim_id}, {"id": claim_id}]},
        **query_options,
    )
    matches = await cursor.to_list(length=2)
    if not matches:
        raise ClaimIdentityError("Reimbursement claim not found", 404)
    if len(matches) != 1:
        raise ClaimIdentityError("Reimbursement identifier is ambiguous; manual resolution required", 409)
    claim = matches[0]
    canonical_id = claim.get("claimId")
    legacy_id = claim.get("id")
    if canonical_id and legacy_id and canonical_id != legacy_id:
        # A request by either alias is not enough to prove which business key
        # the existing record intends. Keep history untouched and fail closed.
        raise ClaimIdentityError("Claim has conflicting canonical and legacy identifiers", 409)
    return claim
