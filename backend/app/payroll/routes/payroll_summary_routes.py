from fastapi import APIRouter, Depends
from app.dependencies import require_permission

router = APIRouter(
    prefix="/payrollSummary",
    tags=["PayrollSummary"],
    dependencies=[Depends(require_permission("payroll.read"))],
)

@router.post("/")
async def execute_business_action():
    return {"message": "PayrollSummary processed successfully"}
