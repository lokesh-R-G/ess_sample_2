from typing import List, Optional
from fastapi import APIRouter, Depends, Query
from app.db.mongo import get_database
from app.dependencies import get_current_user, require_permission
from app.employee.controllers.employee_emergency_contact_controller import EmployeeEmergencyContactController
from app.employee.schemas.employee_emergency_contact import EmployeeEmergencyContactCreate, EmployeeEmergencyContactUpdate, EmployeeEmergencyContactResponse

router = APIRouter(prefix="/employeeEmergencyContacts", tags=["EmployeeEmergencyContact"])

def get_controller(db = Depends(get_database)) -> EmployeeEmergencyContactController:
    return EmployeeEmergencyContactController(db)

@router.post("/", response_model=EmployeeEmergencyContactResponse)
async def create(data: EmployeeEmergencyContactCreate, controller: EmployeeEmergencyContactController = Depends(get_controller), user: dict = Depends(require_permission("employee.manage"))):
    return await controller.create(data, user.get("empId"))

@router.get("/")
async def get_all(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    search: Optional[str] = None,
    employeeId: Optional[str] = None,
    status: Optional[str] = None,
    controller: EmployeeEmergencyContactController = Depends(get_controller),
    user: dict = Depends(require_permission("employee.read"))
):
    query = {}
    if employeeId: query["employeeId"] = employeeId
    if status: query["status"] = status
    return await controller.get_all(query, skip, limit, search)

@router.get("/{id}", response_model=EmployeeEmergencyContactResponse)
async def get_by_id(id: str, controller: EmployeeEmergencyContactController = Depends(get_controller), user: dict = Depends(require_permission("employee.read"))):
    return await controller.get_by_id(id)

@router.put("/{id}", response_model=EmployeeEmergencyContactResponse)
async def update(id: str, data: EmployeeEmergencyContactUpdate, controller: EmployeeEmergencyContactController = Depends(get_controller), user: dict = Depends(require_permission("employee.manage"))):
    return await controller.update(id, data, user.get("empId"))

@router.delete("/{id}")
async def delete(id: str, controller: EmployeeEmergencyContactController = Depends(get_controller), user: dict = Depends(require_permission("employee.manage"))):
    return await controller.delete(id, user.get("empId"))
