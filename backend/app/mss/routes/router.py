from fastapi import APIRouter, Depends
from app.dependencies import require_permission

router = APIRouter(prefix="/mss", tags=["Manager Self Service Engine"])

@router.get("/dashboard")
async def mss_dashboard(_user=Depends(require_permission("leave.approve"))):
    return {"status": "Success", "message": "MSS Dashboard aggregated."}

@router.get("/approvals")
async def mss_approvals(_user=Depends(require_permission("leave.approve"))):
    return {"status": "Success", "message": "Pending approvals fetched via Workflow Engine."}
