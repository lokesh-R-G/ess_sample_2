from fastapi import APIRouter, Depends
from app.dependencies import get_current_user

router = APIRouter(prefix="/ess", tags=["Employee Self Service Engine"])

@router.get("/dashboard")
async def ess_dashboard(_user=Depends(get_current_user)):
    return {"status": "Success", "message": "ESS Dashboard data aggregated."}

@router.get("/payslips")
async def ess_payslips(_user=Depends(get_current_user)):
    return {"status": "Success", "message": "ESS Payslips fetched from Payslip Engine."}
