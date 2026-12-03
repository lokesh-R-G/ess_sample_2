from typing import List, Optional
from fastapi import APIRouter, Depends, Query
from app.db.mongo import get_database
from app.dependencies import get_current_user, require_permission
from app.organization.controllers.essl_machine_controller import ESSLMachineController
from app.organization.schemas.essl_machine import ESSLMachineCreate, ESSLMachineUpdate, ESSLMachineResponse

router = APIRouter(prefix="/essl-machines", tags=["ESSL Machine"])

def get_controller(db = Depends(get_database)) -> ESSLMachineController:
    return ESSLMachineController(db)

@router.post("/", response_model=ESSLMachineResponse)
async def create(data: ESSLMachineCreate, controller: ESSLMachineController = Depends(get_controller), user: dict = Depends(require_permission("organization.manage"))):
    return await controller.create(data, user.get("empId"))

@router.get("/")
async def get_all(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    search: Optional[str] = None,
    status: Optional[str] = None,
    controller: ESSLMachineController = Depends(get_controller),
    user: dict = Depends(require_permission("organization.read"))
):
    query = {}
    if status: query["status"] = status
    return await controller.get_all(query, skip, limit, search)

@router.get("/{id}", response_model=ESSLMachineResponse)
async def get_by_id(id: str, controller: ESSLMachineController = Depends(get_controller), user: dict = Depends(require_permission("organization.read"))):
    return await controller.get_by_id(id)

@router.put("/{id}", response_model=ESSLMachineResponse)
async def update(id: str, data: ESSLMachineUpdate, controller: ESSLMachineController = Depends(get_controller), user: dict = Depends(require_permission("organization.manage"))):
    return await controller.update(id, data, user.get("empId"))

@router.delete("/{id}")
async def delete(id: str, controller: ESSLMachineController = Depends(get_controller), user: dict = Depends(require_permission("organization.manage"))):
    return await controller.delete(id, user.get("empId"))
