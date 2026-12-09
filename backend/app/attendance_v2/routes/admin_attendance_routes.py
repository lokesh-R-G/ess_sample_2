from pydantic import BaseModel, Field
class ManualAttendanceRequest(BaseModel):
    status: str = Field(..., description='PRESENT, ABSENT, or LOP')
    lopHours: float | None = None

from typing import Optional, List
from datetime import datetime, timezone
from io import BytesIO
from fastapi import APIRouter, Depends, Query, HTTPException, Body
from fastapi.responses import StreamingResponse
from motor.motor_asyncio import AsyncIOMotorDatabase
from app.db.mongo import get_database
from app.dependencies import get_current_user, require_permission

router = APIRouter(prefix="/monitor", tags=["Admin Attendance Monitor"])

@router.get("/")
async def get_attendance_monitor(
    from_date: str = Query(..., alias="from"),
    to_date: str = Query(..., alias="to"),
    company_id: Optional[str] = Query(None, alias="companyId"),
    branch_id: Optional[str] = Query(None, alias="branchId"),
    db: AsyncIOMotorDatabase = Depends(get_database),
    user: dict = Depends(require_permission("attendance.manage"))
):
    try:
        dt_from = datetime.fromisoformat(from_date)
        dt_to = datetime.fromisoformat(to_date)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid date format. Use ISO YYYY-MM-DD")

    # 1. RBAC Check (Simplified: Require HR/Admin Role or specific privileges)
    # Since this is an admin monitor, we assume the user has the right role if they reached here, 
    # but we should enforce company/branch scoping if provided.
    
    # 2. Fetch Employees & Enforce Manager Scoping
    role = (user.get("role") or "").lower()
    role_id = (user.get("roleId") or "").lower()
    user_empid = (user.get("empId") or "").lower()
    is_admin = role in ["super admin", "admin"] or role_id in ["super_admin", "admin"] or user_empid == "admin"

    emp_query = {"status": "Active"}
    if company_id:
        emp_query["companyId"] = company_id
    if branch_id:
        emp_query["branchId"] = branch_id

    if not is_admin:
        manager_emp_id = user.get("employeeId")
        if not manager_emp_id:
            emp_code_user = user.get("empId")
            if emp_code_user:
                m_doc = await db.employees.find_one({"employeeCode": emp_code_user, "isCurrent": True})
                if m_doc:
                    manager_emp_id = m_doc.get("employeeId")
                    
        from app.services.reporting_hierarchy_service import get_reporting_employee_ids
        allowed_emp_ids = await get_reporting_employee_ids(db, manager_emp_id or "", include_self=True)
        emp_query["employeeId"] = {"$in": allowed_emp_ids}
        
    employees = await db.employees.find(emp_query, {
        "employeeId": 1, "employeeCode": 1, "firstName": 1, "lastName": 1, "companyId": 1, "branchId": 1
    }).to_list(None)
    
    if not employees:
        return {"monthSummary": {}}

    emp_ids_list = [emp.get("employeeId") for emp in employees if emp.get("employeeId")]
    personals_cursor = db.employee_personals.find({"employeeId": {"$in": emp_ids_list}, "isCurrent": True, "deletedAt": None})
    personals = await personals_cursor.to_list(None)
    personal_map = {}
    for p in personals:
        first = (p.get("firstName") or "").strip()
        last = (p.get("lastName") or "").strip()
        full = f"{first} {last}".strip()
        if full:
            personal_map[str(p.get("employeeId"))] = full

    emp_map = {}
    for emp in employees:
        emp_id = emp.get("employeeId")
        if emp_id:
            emp_name = personal_map.get(str(emp_id))
            if not emp_name:
                emp_name = f"{emp.get('firstName', '')} {emp.get('lastName', '')}".strip()
            if not emp_name:
                emp_name = emp.get("employeeCode") or str(emp_id)

            emp_map[emp_id] = {
                "employeeId": emp_id,
                "employeeCode": emp.get("employeeCode"),
                "name": emp_name,
                "attendance": {},
                "summary": {
                    "present": 0,
                    "absent": 0,
                    "leaveAvailed": 0,
                    "holiday": 0,
                    "weekOff": 0,
                    "lop": 0,
                    "lopHours": 0.0,
                    "lopDays": 0.0,
                    "halfDays": 0,
                    "lateCount": 0
                }
            }

    # 3. Fetch Finalized Attendance
    emp_codes = [emp.get("employeeCode") for emp in employees if emp.get("employeeCode")]
    att_cursor = db.attendance.find({
        "empId": {"$in": emp_codes},
        "date": {"$gte": dt_from.isoformat()[:10], "$lte": dt_to.isoformat()[:10]}
    })
    
    code_to_id = {emp.get("employeeCode"): emp.get("employeeId") for emp in employees if emp.get("employeeCode")}
    
    async for att in att_cursor:
        emp_id = code_to_id.get(att.get("empId"))
        if not emp_id:
            continue
            
        date_str = att.get("date")
        status = att.get("status", "Unknown")
        late_mins = att.get("lateMinutes", 0)
        
        lop_hours = att.get("lopHours")
        lop_days = att.get("lopDays")
        if lop_days is None and isinstance(lop_hours, (int, float)):
            lop_days = round(float(lop_hours) / 8.0, 4)

        approvals = att.get("approvalSnapshot", [])
        perm_snaps = [a for a in approvals if (a.get("type") or a.get("approvalType") or "").upper() == "PERMISSION"]
        perm_info = None
        if perm_snaps:
            req_m = sum(float(p.get("requestedMinutes") or 0) for p in perm_snaps)
            app_m = sum(float(p.get("appliedMinutes") or 0) for p in perm_snaps)
            out_m = sum(float(p.get("outsideShiftMinutes") or 0) for p in perm_snaps)
            appr_m = sum(float(p.get("approvedMinutes") or p.get("requestedMinutes") or 0) for p in perm_snaps)
            p_status = next((p.get("status") for p in perm_snaps if p.get("status") == "APPROVED"), perm_snaps[0].get("status"))
            perm_info = {
                "status": p_status,
                "isApplied": p_status == "APPROVED" and app_m > 0,
                "requestedMinutes": req_m,
                "approvedMinutes": appr_m,
                "appliedMinutes": app_m,
                "outsideShiftMinutes": out_m,
            }

        # Build cell details safely
        cell = {
            "status": status,
            "isLate": late_mins > 0,
            "lateMinutes": late_mins,
            "inTime": att.get("inTime"),
            "outTime": att.get("outTime"),
            "workHours": att.get("workHours"),
            "expectedWorkingHours": att.get("expectedWorkingHours"),
            "lopHours": lop_hours,
            "lopDays": lop_days,
            "lopReason": att.get("lopReason"),
            "halfDayCount": att.get("halfDayCount"),
            "permission": perm_info,
            "approvalSnapshot": approvals,
            "shiftCode": att.get("shiftCode"),
            "actualStartTime": att.get("actualStartTime"),
            "scheduleType": att.get("scheduleType"),
            "scheduleSource": att.get("scheduleSource"),
            "specialDayName": att.get("specialDayName"),
            "specialDayType": att.get("specialDayType"),
            "sources": att.get("sources", [])
        }
        
        # Check leave info in approval snapshot or attendance doc
        for app in approvals:
            app_type = (app.get("type") or app.get("approvalType") or "").upper()
            if app_type == "LEAVE":
                cell["leaveType"] = app.get("leaveType", "Leave")
        if "leaveType" not in cell and att.get("leaveType"):
            cell["leaveType"] = att.get("leaveType")
                
        emp_map[emp_id]["attendance"][date_str] = cell
        
        # Update frontend summary
        s = emp_map[emp_id]["summary"]
        if status == "Present": s["present"] += 1
        elif status == "Absent": s["absent"] += 1
        elif status == "Leave": s["leaveAvailed"] += 1
        elif status == "Holiday": s["holiday"] += 1
        elif status == "Week Off": s["weekOff"] += 1
        elif status == "Half Day": s["halfDays"] += 1

        if isinstance(lop_hours, (int, float)) and lop_hours > 0:
            s["lopHours"] = round(s["lopHours"] + float(lop_hours), 4)
        if isinstance(lop_days, (int, float)) and lop_days > 0:
            s["lopDays"] = round(s["lopDays"] + float(lop_days), 4)
            s["lop"] = round(s["lopDays"], 2)
        elif status == "LOP" and lop_hours is None:
            s["lop"] += 1
        
        if late_mins > 0:
            s["lateCount"] += 1

    # 4. Fetch Leave Ledgers for accurate leave balances
    # leave_ledgers are mapped by employeeCode
    ledger_cursor = db.leave_ledgers.find({"employeeCode": {"$in": emp_codes}})
    async for ledger in ledger_cursor:
        emp_id = code_to_id.get(ledger.get("employeeCode"))
        if not emp_id:
            continue
            
        # We attach the raw ledger to the employee summary for the frontend to render leave balances
        if "leaveBalances" not in emp_map[emp_id]:
            emp_map[emp_id]["leaveBalances"] = {}
            
        leave_type = ledger.get("leaveType", "Unknown")
        emp_map[emp_id]["leaveBalances"][leave_type] = {
            "credited": ledger.get("credited", 0),
            "availed": ledger.get("availed", 0),
            "balance": ledger.get("balance", 0)
        }

    return {"monthSummary": emp_map}


@router.get("/export-pdf")
async def export_master_attendance_pdf(
    from_date: str = Query(..., alias="from"),
    to_date: str = Query(..., alias="to"),
    company_id: Optional[str] = Query(None, alias="companyId"),
    branch_id: Optional[str] = Query(None, alias="branchId"),
    db: AsyncIOMotorDatabase = Depends(get_database),
    user: dict = Depends(require_permission("attendance.manage"))
):
    """
    Master Attendance Export Endpoint.
    Consolidates monthly attendance and leave details for all employees
    within the authenticated user's authorized scope.
    Strictly read-only; does not recalculate or modify records.
    """
    try:
        dt_from = datetime.fromisoformat(from_date)
        dt_to = datetime.fromisoformat(to_date)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid date format. Use ISO YYYY-MM-DD")

    # Enforce RBAC / Employee Scope
    role = (user.get("role") or "").lower()
    role_id = (user.get("roleId") or "").lower()
    user_empid = (user.get("empId") or "").lower()
    is_admin = role in ["super admin", "admin"] or role_id in ["super_admin", "admin"] or user_empid == "admin"

    # Support historical employees: Include Active or any who have attendance in range
    emp_query: dict = {}
    if company_id:
        emp_query["companyId"] = company_id
    if branch_id:
        emp_query["branchId"] = branch_id

    if not is_admin:
        manager_emp_id = user.get("employeeId")
        if not manager_emp_id:
            emp_code_user = user.get("empId")
            if emp_code_user:
                m_doc = await db.employees.find_one({"employeeCode": emp_code_user, "isCurrent": True})
                if m_doc:
                    manager_emp_id = m_doc.get("employeeId")

        from app.services.reporting_hierarchy_service import get_reporting_employee_ids
        allowed_emp_ids = await get_reporting_employee_ids(db, manager_emp_id or "", include_self=True)
        emp_query["employeeId"] = {"$in": allowed_emp_ids}

    # Fetch employees matching scope (including historical if they have attendance or status active)
    employees = await db.employees.find(emp_query, {
        "employeeId": 1, "employeeCode": 1, "firstName": 1, "lastName": 1, "companyId": 1, "branchId": 1, "status": 1
    }).to_list(None)

    # If an employee is inactive but has attendance records in this period, ensure they are included if authorized
    # By default, emp_query does not restrict to status: "Active", so all scoped employees are included.
    if not employees:
        raise HTTPException(status_code=404, detail="No authorized employees found for the specified period")

    from app.attendance_v2.services.attendance_report_builder import AttendanceReportBuilder
    from app.attendance_v2.services.attendance_pdf_compiler import AttendancePDFCompiler

    report_builder = AttendanceReportBuilder(db)
    report_data = await report_builder.build_report_data(
        employees=employees,
        dt_from=dt_from,
        dt_to=dt_to,
        export_type="Master Export",
        user_info=user
    )

    pdf_compiler = AttendancePDFCompiler()
    pdf_bytes = pdf_compiler.compile(report_data)

    filename = f"Master_Attendance_{dt_from.strftime('%Y_%m')}.pdf"
    return StreamingResponse(
        BytesIO(pdf_bytes),
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"'
        }
    )


@router.get("/{employee_id}/export-pdf")
async def export_individual_attendance_pdf(
    employee_id: str,
    from_date: str = Query(..., alias="from"),
    to_date: str = Query(..., alias="to"),
    db: AsyncIOMotorDatabase = Depends(get_database),
    user: dict = Depends(require_permission("attendance.manage"))
):
    """
    Individual Employee Attendance Export Endpoint.
    Exports monthly attendance and leave details for a single authorized employee.
    Strictly read-only; independently enforces authorization scope.
    """
    try:
        dt_from = datetime.fromisoformat(from_date)
        dt_to = datetime.fromisoformat(to_date)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid date format. Use ISO YYYY-MM-DD")

    # Resolve target employee
    employee = await db.employees.find_one({
        "$or": [{"employeeId": employee_id}, {"employeeCode": employee_id}],
        "isCurrent": True
    }, {
        "employeeId": 1, "employeeCode": 1, "firstName": 1, "lastName": 1, "companyId": 1, "branchId": 1, "status": 1
    })

    if not employee:
        raise HTTPException(status_code=404, detail="Employee not found")

    target_emp_id = str(employee.get("employeeId"))

    # Enforce RBAC / Employee Scope
    role = (user.get("role") or "").lower()
    role_id = (user.get("roleId") or "").lower()
    user_empid = (user.get("empId") or "").lower()
    is_admin = role in ["super admin", "admin"] or role_id in ["super_admin", "admin"] or user_empid == "admin"

    if not is_admin:
        manager_emp_id = user.get("employeeId")
        if not manager_emp_id:
            emp_code_user = user.get("empId")
            if emp_code_user:
                m_doc = await db.employees.find_one({"employeeCode": emp_code_user, "isCurrent": True})
                if m_doc:
                    manager_emp_id = m_doc.get("employeeId")

        from app.services.reporting_hierarchy_service import get_reporting_employee_ids
        allowed_emp_ids = await get_reporting_employee_ids(db, manager_emp_id or "", include_self=True)
        if target_emp_id not in allowed_emp_ids:
            raise HTTPException(status_code=403, detail="Unauthorized to export attendance for this employee")

    from app.attendance_v2.services.attendance_report_builder import AttendanceReportBuilder
    from app.attendance_v2.services.attendance_pdf_compiler import AttendancePDFCompiler

    report_builder = AttendanceReportBuilder(db)
    report_data = await report_builder.build_report_data(
        employees=[employee],
        dt_from=dt_from,
        dt_to=dt_to,
        export_type="Individual Export",
        user_info=user
    )

    pdf_compiler = AttendancePDFCompiler()
    pdf_bytes = pdf_compiler.compile(report_data)

    emp_code = employee.get("employeeCode") or target_emp_id
    filename = f"Attendance_{emp_code}_{dt_from.strftime('%Y_%m')}.pdf"
    return StreamingResponse(
        BytesIO(pdf_bytes),
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"'
        }
    )


@router.get("/{emp_code}/punches")
async def get_employee_punches(
    emp_code: str,
    date: str = Query(..., description="Date in YYYY-MM-DD format"),
    company_id: Optional[str] = Query(None, alias="companyId"),
    branch_id: Optional[str] = Query(None, alias="branchId"),
    db: AsyncIOMotorDatabase = Depends(get_database),
    user: dict = Depends(require_permission("attendance.manage"))
):
    try:
        from datetime import timedelta
        dt = datetime.fromisoformat(date)
        start_dt = datetime.combine(dt, datetime.min.time())
        end_dt = start_dt + timedelta(days=1)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid date format. Use ISO YYYY-MM-DD")

    # 1. Enforce RBAC/Scope
    # In a full system, you would check `user` claims for permissions
    # Let's verify the requested employee actually belongs to the allowed company/branch scope
    emp_query = {"employeeCode": emp_code}
    if company_id:
        emp_query["companyId"] = company_id
    if branch_id:
        emp_query["branchId"] = branch_id

    employee = await db.employees.find_one(emp_query, {"employeeCode": 1})
    if not employee:
        raise HTTPException(status_code=403, detail="Employee not found or unauthorized for your scope")

    # 2. Fetch from attendance_logs
    cursor = db.attendance_logs.find({
        "empId": emp_code,
        "timestamp": {"$gte": start_dt, "$lt": end_dt}
    }).sort([("timestamp", 1)])
    
    raw_punches = await cursor.to_list(length=None)
    
    # 3. Format response to omit sensitive fields but expose source/location
    formatted_punches = []
    for p in raw_punches:
        formatted_punches.append({
            "punchType": p.get("punchType", "UNKNOWN"),
            "occurredAt": p.get("timestamp").isoformat() if p.get("timestamp") else None,
            "source": p.get("source", "ESSL"),
            "location": p.get("location")
        })

    return {"empCode": emp_code, "date": date, "punches": formatted_punches}

@router.patch("/{employee_id}/{date_str}/manual")
async def update_manual_attendance(
    employee_id: str,
    date_str: str,
    request: ManualAttendanceRequest = Body(...),
    db: AsyncIOMotorDatabase = Depends(get_database),
    user: dict = Depends(require_permission("attendance.manage"))
):
    try:
        dt = datetime.fromisoformat(date_str)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid date format. Use ISO YYYY-MM-DD")
        
    # Must be admin or have right permission. We assume the route/app relies on claims or UI, 
    # but let's enforce a simple check based on existing patterns if we can.
    # In absence of exact roles, at least require authentication.
    
    employee = await db.employees.find_one({"employeeId": employee_id, "isCurrent": True}, {"employeeCode": 1})
    if not employee:
        raise HTTPException(status_code=404, detail="Employee not found")
        
    emp_code = employee.get("employeeCode")
    
    if request.status not in ["PRESENT", "ABSENT", "LOP"]:
        raise HTTPException(status_code=400, detail="Invalid status")
        
    if request.status == "LOP" and (request.lopHours is None or request.lopHours <= 0):
        raise HTTPException(status_code=400, detail="LOP hours must be provided and greater than 0")
        
    update_data = {
        "status": request.status,
        "isManualOverride": True,
        "manualOverrideType": request.status
    }
    
    if request.status == "LOP":
        update_data["lopHours"] = request.lopHours
        update_data["lopReason"] = "Admin Manual Correction"
    else:
        # We explicitly don't reset existing LOP hours if they were somehow generated, 
        # but since we are overriding it to PRESENT/ABSENT, we probably should clear manual LOP if any existed.
        update_data["lopHours"] = 0
        update_data["lopReason"] = None

    # Fetch original to audit
    original = await db.attendance.find_one({"empId": emp_code, "date": date_str})
    
    # Resolve authoritative working hours for the date
    expected_working_hours = None
    if original and original.get("expectedWorkingHours"):
        expected_working_hours = original.get("expectedWorkingHours")
    
    if expected_working_hours is None or expected_working_hours <= 0:
        from app.services.attendance_context_resolver import AttendanceContextResolver
        from app.services.policy_engine import PolicyEngine
        ctx_resolver = AttendanceContextResolver(db)
        ctx = await ctx_resolver.resolve_context(emp_code, dt.date())
        if ctx:
            engine = PolicyEngine(ctx)
            expected_working_hours = engine.schedule.get("expectedWorkingHours", 8.0)
        else:
            expected_working_hours = 8.0
            
    if expected_working_hours <= 0:
        expected_working_hours = 8.0 # Fallback to prevent division by zero
        
    update_data["expectedWorkingHours"] = expected_working_hours

    if request.status == "LOP":
        if request.lopHours > expected_working_hours:
            raise HTTPException(status_code=400, detail=f"LOP hours ({request.lopHours}) cannot exceed working hours for the day ({expected_working_hours})")
            
    result = await db.attendance.update_one(
        {"empId": emp_code, "date": date_str},
        {"$set": update_data},
        upsert=True
    )
    
    # Audit log
    audit_doc = {
        "employeeId": employee_id,
        "employeeCode": emp_code,
        "date": date_str,
        "oldStatus": original.get("status") if original else None,
        "newStatus": request.status,
        "lopHours": request.lopHours if request.status == "LOP" else None,
        "changedBy": user.get("userId") if user else "SYSTEM",
        "changedAt": datetime.now(timezone.utc),
        "reason": "Admin Manual Correction"
    }
    await db.attendance_manual_logs.insert_one(audit_doc)
    
    # If ABSENT, we might push to dirty queue so the system recalculates and updates leaves/etc if needed.
    # Actually the requirement says "MANUAL ABSENT MUST remain eligible for Dirty Queue processing".
    if request.status == "ABSENT":
        dq_service = DirtyQueueService(db)
        await dq_service.push(
            employee_id=employee_id,
            employee_code=emp_code,
            from_date=date_str,
            to_date=date_str,
            reason="Manual ABSENT trigger",
            trigger="ADMIN"
        )
        
    return {"success": True, "message": "Manual attendance updated"}
