from fastapi import APIRouter, Depends, HTTPException, Request
from motor.motor_asyncio import AsyncIOMotorDatabase
from pydantic import BaseModel, ConfigDict
from typing import Literal, Optional

from app.db.mongo import get_database
from app.dependencies import get_current_user, require_permission

from app.reimbursement.schemas import TripSheetRequest
from app.reimbursement.repositories.claim_identity import ClaimIdentityError, resolve_claim_by_id
from app.reimbursement.services.reimbursement_service import ReimbursementService

router = APIRouter(tags=["Reimbursement Engine"])
def self_context(user: dict = Depends(get_current_user)) -> dict:
    return {"empId": user.get("empId"), "employeeId": user.get("employeeId")}


def manager_collection_context(user: dict = Depends(get_current_user)) -> dict:
    return {"managerId": user.get("employeeId") or user.get("empId")}


def accounts_company_context(user: dict = Depends(get_current_user)) -> dict:
    return {"companyId": user.get("companyId")}
async def claim_context(request: Request, db: AsyncIOMotorDatabase = Depends(get_database)) -> dict:
    claim_id = request.path_params.get("claim_id")
    if not claim_id:
        return {}
    try:
        claim = await resolve_claim_by_id(db, claim_id)
    except ClaimIdentityError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    return {
        "companyId": claim.get("companyIdAtExpense") or claim.get("companyId"),
        "branchId": claim.get("branchIdAtExpense") or claim.get("branchId"),
        "empId": claim.get("employeeId"),
        "employeeId": claim.get("employeeId"),
    }


class AccountsModifyReimbursementRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mode: Optional[Literal["INPUTS", "OVERRIDE", "INPUTS_AND_OVERRIDE"]] = None
    distanceKm: Optional[float] = None
    amount: Optional[float] = None
    modificationReason: str
    expectedRevision: Optional[int] = None


@router.patch(
    "/claims/{claim_id}/accounts-modify",
    dependencies=[Depends(require_permission("reimbursement.manage", resource_context_provider=claim_context))],
)
async def accounts_modify_reimbursement(
    claim_id: str,
    payload: AccountsModifyReimbursementRequest,
    db: AsyncIOMotorDatabase = Depends(get_database),
    current_user: dict = Depends(get_current_user),
):
    has_inputs = payload.distanceKm is not None
    has_override = payload.amount is not None
    inferred_mode = "INPUTS_AND_OVERRIDE" if has_inputs and has_override else "INPUTS" if has_inputs else "OVERRIDE" if has_override else None
    mode = payload.mode or inferred_mode
    if not mode or (mode == "INPUTS" and (not has_inputs or has_override)) or (mode == "OVERRIDE" and (has_inputs or not has_override)) or (mode == "INPUTS_AND_OVERRIDE" and not (has_inputs and has_override)):
        raise HTTPException(status_code=400, detail="Modification mode does not match the supplied financial fields")

    service = ReimbursementService(db)
    try:
        return await service.modify_claim(
            claim_id=claim_id,
            accounts_id=current_user.get("employeeId"),
            distance_km=payload.distanceKm,
            amount_override=payload.amount,
            reason=payload.modificationReason,
            expected_revision=payload.expectedRevision,
        )
    except ValueError as exc:
        status_code = getattr(exc, "status_code", None) or (409 if any(word in str(exc).lower() for word in ("stale", "concurrent", "revision")) else 400)
        raise HTTPException(status_code=status_code, detail=str(exc)) from exc


@router.post("/trip-sheet", dependencies=[Depends(require_permission("reimbursement.create", resource_context_provider=self_context))])
async def create_trip_sheet(req: TripSheetRequest, db: AsyncIOMotorDatabase = Depends(get_database), current_employee: dict = Depends(get_current_user)):
    service = ReimbursementService(db)
    try:
        employment = current_employee.get("employment", {})
        return await service.create_trip_sheet_claim(
            employee_id=current_employee["employeeId"],
            company_id=employment.get("companyId"),
            branch_id=employment.get("branchId"),
            req=req
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/my-claims", dependencies=[Depends(require_permission("reimbursement.read", resource_context_provider=self_context))])
async def get_my_claims(db: AsyncIOMotorDatabase = Depends(get_database), current_employee: dict = Depends(get_current_user)):
    service = ReimbursementService(db)
    return await service.get_my_claims(current_employee["employeeId"])


@router.get("/approvals/pending", dependencies=[Depends(require_permission("reimbursement.approve", resource_context_provider=manager_collection_context))])
async def get_pending_hod_claims(db: AsyncIOMotorDatabase = Depends(get_database), current_employee: dict = Depends(get_current_user)):
    service = ReimbursementService(db)
    return await service.get_hod_pending_claims(current_employee.get("companyId"), current_employee["employeeId"])


class ActionReq(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["APPROVE", "REJECT"]
    reason: Optional[str] = None
    expectedRevision: Optional[int] = None


@router.post("/approvals/{claim_id}/action", dependencies=[Depends(require_permission("reimbursement.approve", resource_context_provider=claim_context))])
async def hod_action(claim_id: str, req: ActionReq, db: AsyncIOMotorDatabase = Depends(get_database), current_employee: dict = Depends(get_current_user)):
    service = ReimbursementService(db)
    try:
        return await service.process_hod_action(claim_id, current_employee["employeeId"], req.action, req.reason, req.expectedRevision)
    except ValueError as e:
        code = getattr(e, "status_code", None) or (409 if any(word in str(e).lower() for word in ("stale", "concurrent", "revision")) else 400)
        raise HTTPException(status_code=code, detail=str(e))


@router.get("/accounts/pending", dependencies=[Depends(require_permission("reimbursement.manage", resource_context_provider=accounts_company_context))])
async def get_pending_accounts_claims(db: AsyncIOMotorDatabase = Depends(get_database), current_employee: dict = Depends(get_current_user)):
    service = ReimbursementService(db)
    return await service.get_accounts_pending_claims(current_employee.get("companyId"))


@router.post("/accounts/{claim_id}/action", dependencies=[Depends(require_permission("reimbursement.manage", resource_context_provider=claim_context))])
async def accounts_action(claim_id: str, req: ActionReq, db: AsyncIOMotorDatabase = Depends(get_database), current_employee: dict = Depends(get_current_user)):
    service = ReimbursementService(db)
    try:
        return await service.process_accounts_action(claim_id, current_employee["employeeId"], req.action, req.reason, req.expectedRevision)
    except ValueError as e:
        code = getattr(e, "status_code", None) or (409 if any(word in str(e).lower() for word in ("stale", "concurrent", "revision")) else 400)
        raise HTTPException(status_code=code, detail=str(e))
