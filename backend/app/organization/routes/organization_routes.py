from typing import List, Optional
from fastapi import APIRouter, Depends, Query
from app.db.mongo import get_database
from app.dependencies import get_current_user, require_permission
from app.organization.controllers.organization_controller import OrganizationController
from app.organization.schemas.organization import OrganizationCreate, OrganizationUpdate, OrganizationResponse

router = APIRouter(prefix="/organizations", tags=["Organization"])

def get_controller(db = Depends(get_database)) -> OrganizationController:
    return OrganizationController(db)

@router.post("/", response_model=OrganizationResponse)
async def create(data: OrganizationCreate, controller: OrganizationController = Depends(get_controller), user: dict = Depends(require_permission("organization.manage"))):
    return await controller.create(data, user.get("empId"))

@router.get("/")
async def get_all(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    search: Optional[str] = None,
    companyId: Optional[str] = None,
    status: Optional[str] = None,
    controller: OrganizationController = Depends(get_controller),
    user: dict = Depends(require_permission("organization.read"))
):
    query = {}
    if companyId: query["companyId"] = companyId
    if status: query["status"] = status
    return await controller.get_all(query, skip, limit, search)

@router.get("/{id}", response_model=OrganizationResponse)
async def get_by_id(id: str, controller: OrganizationController = Depends(get_controller), user: dict = Depends(require_permission("organization.read"))):
    return await controller.get_by_id(id)

@router.put("/{id}", response_model=OrganizationResponse)
async def update(id: str, data: OrganizationUpdate, controller: OrganizationController = Depends(get_controller), user: dict = Depends(require_permission("organization.manage"))):
    return await controller.update(id, data, user.get("empId"))

@router.delete("/{id}")
async def delete(id: str, controller: OrganizationController = Depends(get_controller), user: dict = Depends(require_permission("organization.manage"))):
    return await controller.delete(id, user.get("empId"))
