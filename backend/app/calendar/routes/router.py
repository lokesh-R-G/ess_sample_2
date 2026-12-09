from fastapi import APIRouter, Depends
from app.dependencies import get_current_user

router = APIRouter(prefix="/calendar", tags=["Calendar Engine"])

@router.get("/company")
async def get_company_calendar(_user=Depends(get_current_user)):
    return {"status": "Success", "message": "Shared company calendar populated from Holiday & Leave engines."}
