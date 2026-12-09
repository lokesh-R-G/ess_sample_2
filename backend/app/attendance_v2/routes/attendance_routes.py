from typing import List, Optional
from fastapi import APIRouter, Depends, Query
from app.db.mongo import get_database
from app.dependencies import get_current_user
from app.attendance_v2.controllers.attendance_controller import AttendanceController
from app.attendance_v2.schemas.attendance import AttendanceCreate, AttendanceUpdate, AttendanceResponse
from app.attendance_v2.services.dirty_queue_service import DirtyQueueService

router = APIRouter(prefix="/attendances", tags=["Attendance"])

def get_controller(db = Depends(get_database)) -> AttendanceController:
    return AttendanceController(db)

@router.post("/", response_model=AttendanceResponse)
async def create(data: AttendanceCreate, controller: AttendanceController = Depends(get_controller), db = Depends(get_database), user: dict = Depends(get_current_user)):
    res = await controller.create(data, user.get("empId"))
    emp_id = getattr(res, "employeeId", None) or (res.get("employeeId") if isinstance(res, dict) else None)
    att_date = getattr(res, "date", None) or (res.get("date") if isinstance(res, dict) else None)
    if emp_id and att_date:
        date_str = str(att_date)[:10]
        await DirtyQueueService(db).push(emp_id, "", date_str, date_str, "Attendance created", "ATTENDANCE_CRUD")
    return res

@router.get("/")
async def get_all(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    search: Optional[str] = None,
    name: Optional[str] = None,
    status: Optional[str] = None,
    controller: AttendanceController = Depends(get_controller),
    user: dict = Depends(get_current_user)
):
    query = {}
    if name: query["name"] = name
    if status: query["status"] = status
    return await controller.get_all(query, skip, limit, search)

@router.get("/{id}", response_model=AttendanceResponse)
async def get_by_id(id: str, controller: AttendanceController = Depends(get_controller), user: dict = Depends(get_current_user)):
    return await controller.get_by_id(id)

@router.put("/{id}", response_model=AttendanceResponse)
async def update(id: str, data: AttendanceUpdate, controller: AttendanceController = Depends(get_controller), db = Depends(get_database), user: dict = Depends(get_current_user)):
    res = await controller.update(id, data, user.get("empId"))
    emp_id = getattr(res, "employeeId", None) or (res.get("employeeId") if isinstance(res, dict) else None)
    att_date = getattr(res, "date", None) or (res.get("date") if isinstance(res, dict) else None)
    if emp_id and att_date:
        date_str = str(att_date)[:10]
        await DirtyQueueService(db).push(emp_id, "", date_str, date_str, "Attendance updated", "ATTENDANCE_CRUD")
    return res

@router.delete("/{id}")
async def delete(id: str, controller: AttendanceController = Depends(get_controller), db = Depends(get_database), user: dict = Depends(get_current_user)):
    existing = await controller.get_by_id(id)
    res = await controller.delete(id, user.get("empId"))
    emp_id = getattr(existing, "employeeId", None) or (existing.get("employeeId") if isinstance(existing, dict) else None)
    att_date = getattr(existing, "date", None) or (existing.get("date") if isinstance(existing, dict) else None)
    if emp_id and att_date:
        date_str = str(att_date)[:10]
        await DirtyQueueService(db).push(emp_id, "", date_str, date_str, "Attendance deleted", "ATTENDANCE_CRUD")
    return res
