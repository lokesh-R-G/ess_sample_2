from typing import List, Optional
from fastapi import APIRouter, Depends, Query
from app.db.mongo import get_database
from app.dependencies import get_current_user
from app.organization.controllers.branch_controller import BranchController
from app.organization.schemas.branch import BranchCreate, BranchUpdate, BranchResponse

router = APIRouter(prefix="/branches", tags=["Branch"])

def get_controller(db = Depends(get_database)) -> BranchController:
    return BranchController(db)

@router.post("/", response_model=BranchResponse)
async def create(data: BranchCreate, controller: BranchController = Depends(get_controller), user: dict = Depends(require_permission("organization.manage"))):
    return await controller.create(data, user.get("empId"))

from app.rbac.context_providers import query_company_context
from app.dependencies import require_permission

@router.get("/")
async def get_all(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    search: Optional[str] = None,
    companyId: Optional[str] = None,
    status: Optional[str] = None,
    controller: BranchController = Depends(get_controller),
    user: dict = Depends(get_current_user),
    _org_read: dict = Depends(require_permission("organization.read", resource_context_provider=query_company_context))
):
    query = {}
    if companyId: query["companyId"] = companyId
    if status: query["status"] = status
    return await controller.get_all(query, skip, limit, search)

@router.get("/{id}", response_model=BranchResponse)
async def get_by_id(id: str, controller: BranchController = Depends(get_controller), user: dict = Depends(require_permission("organization.read"))):
    return await controller.get_by_id(id)

@router.put("/{id}", response_model=BranchResponse)
async def update(id: str, data: BranchUpdate, controller: BranchController = Depends(get_controller), user: dict = Depends(require_permission("organization.manage"))):
    return await controller.update(id, data, user.get("empId"))

@router.delete("/{id}")
async def delete(id: str, controller: BranchController = Depends(get_controller), user: dict = Depends(require_permission("organization.manage"))):
    return await controller.delete(id, user.get("empId"))
