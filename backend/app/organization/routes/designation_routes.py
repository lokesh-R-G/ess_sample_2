from typing import List, Optional
from fastapi import APIRouter, Depends, Query
from app.db.mongo import get_database
from app.dependencies import get_current_user, require_permission
from app.organization.controllers.designation_controller import DesignationController
from app.organization.schemas.designation import DesignationCreate, DesignationUpdate, DesignationResponse

router = APIRouter(prefix="/designations", tags=["Designation"])

def get_controller(db = Depends(get_database)) -> DesignationController:
    return DesignationController(db)

@router.post("/", response_model=DesignationResponse)
async def create(data: DesignationCreate, controller: DesignationController = Depends(get_controller), user: dict = Depends(require_permission("organization.manage"))):
    return await controller.create(data, user.get("empId"))

@router.get("/")
async def get_all(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    search: Optional[str] = None,
    companyId: Optional[str] = None,
    status: Optional[str] = None,
    controller: DesignationController = Depends(get_controller),
    user: dict = Depends(require_permission("organization.read"))
):
    query = {}
    if companyId: query["companyId"] = companyId
    if status: query["status"] = status
    return await controller.get_all(query, skip, limit, search)

@router.get("/{id}", response_model=DesignationResponse)
async def get_by_id(id: str, controller: DesignationController = Depends(get_controller), user: dict = Depends(require_permission("organization.read"))):
    return await controller.get_by_id(id)

@router.put("/{id}", response_model=DesignationResponse)
async def update(id: str, data: DesignationUpdate, controller: DesignationController = Depends(get_controller), user: dict = Depends(require_permission("organization.manage"))):
    return await controller.update(id, data, user.get("empId"))

@router.delete("/{id}")
async def delete(id: str, controller: DesignationController = Depends(get_controller), user: dict = Depends(require_permission("organization.manage"))):
    return await controller.delete(id, user.get("empId"))
