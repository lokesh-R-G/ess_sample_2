from fastapi import APIRouter, Depends
from app.dependencies import require_permission

router = APIRouter(prefix="/compliance", tags=["Compliance Engine"])

@router.post("/pf/register")
async def register_pf(_user=Depends(require_permission("payroll.manage"))):
    return {"status": "Success", "message": "PF Register generated for the month."}

@router.post("/pt/register")
async def register_pt(_user=Depends(require_permission("payroll.manage"))):
    return {"status": "Success", "message": "PT Register recorded from manual inputs."}
