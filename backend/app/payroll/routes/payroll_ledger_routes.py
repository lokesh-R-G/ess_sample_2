from fastapi import APIRouter, Depends
from app.dependencies import require_permission

router = APIRouter(
    prefix="/payrollLedger",
    tags=["PayrollLedger"],
    dependencies=[Depends(require_permission("payroll.read"))],
)

@router.post("/")
async def execute_business_action():
    return {"message": "PayrollLedger processed successfully"}
