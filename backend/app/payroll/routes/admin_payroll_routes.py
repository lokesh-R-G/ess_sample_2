from fastapi import APIRouter, Depends, HTTPException, Query, Body
from motor.motor_asyncio import AsyncIOMotorDatabase
from typing import List, Optional, Dict, Any
from datetime import datetime

from app.db.mongo import get_database
from app.dependencies import require_permission, get_current_user

async def company_context(companyId: str) -> dict:
    return {"companyId": companyId}

async def cycle_context(cycleId: str = Query(None, description="Payroll Cycle ID"), cycle_id: str = None, payload: dict = Body(None), db: AsyncIOMotorDatabase = Depends(get_database)) -> dict:
    cid = cycleId or cycle_id
    if not cid and payload and "payrollCycleId" in payload:
        cid = payload["payrollCycleId"]
    if cid:
        from bson import ObjectId
        cycle = await db.payroll_cycles.find_one({"_id": ObjectId(cid)})
        if cycle:
            return {"companyId": cycle.get("companyId")}
    return {}

async def deduction_context(deduction_id: str, db: AsyncIOMotorDatabase = Depends(get_database)) -> dict:
    from bson import ObjectId
    doc = await db.manual_payroll_adjustments.find_one({"_id": ObjectId(deduction_id)})
    if doc:
        return {"companyId": doc.get("companyId")}
    return {}

from app.domain_models import AuthUser, PayrollCycle
from app.deduction.models.manual_deduction import ManualPayrollAdjustment
from app.payroll.services.payroll_processor import PayrollProcessor
from app.payroll.services.payslip_service import PayslipService
from bson import ObjectId

router = APIRouter()

# 1. LEAVE BALANCES
@router.get("/leave-balances")
async def get_leave_balances(
    companyId: str,
    cycleId: str = Query(..., description="Payroll Cycle ID"),
    branchId: Optional[str] = None,
    db: AsyncIOMotorDatabase = Depends(get_database),
    _admin = Depends(require_permission("payroll.calculate", resource_context_provider=cycle_context))
):
    from app.employee.repositories.employee_repository import EmployeeRepository
    
    emp_repo = EmployeeRepository(db)
    # We might need cycle start/end, but cycle is not fetched here yet. We can just fetch current for leave balances, or fetch the cycle.
    cycle = await db.payroll_cycles.find_one({"_id": ObjectId(cycleId)})
    if not cycle:
        raise HTTPException(status_code=404, detail="Cycle not found")
        
    employees = await emp_repo.get_company_employees(
        company_id=companyId, 
        branch_id=branchId, 
        cycle_start=cycle.get("startDate"), 
        cycle_end=cycle.get("endDate")
    )
    employee_ids = [e["employeeId"] for e in employees]
    
    # Fetch leave ledgers
    ledgers = await db.leave_ledgers.find({
        "employeeId": {"$in": employee_ids}
    }).to_list(length=5000)
    
    # Group by employeeId
    result = []
    for emp in employees:
        emp_ledgers = [l for l in ledgers if l["employeeId"] == emp["employeeId"]]
        
        # Build dynamic breakdown
        breakdown = {}
        total_credited = 0
        total_availed = 0
        total_balance = 0
        lop_days = 0 # Normally fetched from attendance aggregator
        
        for ledger in emp_ledgers:
            lt = ledger.get("leaveType", "UNKNOWN")
            cr = ledger.get("credited", 0.0)
            av = ledger.get("availed", 0.0)
            bal = ledger.get("balance", 0.0)
            
            breakdown[lt] = {
                "credited": cr,
                "availed": av,
                "balance": bal
            }
            
            total_credited += cr
            total_availed += av
            total_balance += bal
            
        result.append({
            "employeeId": emp["employeeId"],
            "employeeCode": emp.get("employeeCode"),
            "employeeName": f"{emp.get('firstName', '')} {emp.get('lastName', '')}".strip(),
            "branchId": emp.get("branchId"),
            "breakdown": breakdown,
            "totalCredited": total_credited,
            "totalAvailed": total_availed,
            "totalBalance": total_balance,
            "lopDays": lop_days
        })
        
    return result

# 2. REIMBURSEMENTS
@router.get("/reimbursements")
async def get_reimbursements(
    companyId: str,
    branchId: Optional[str] = None,
    payrollCycleId: Optional[str] = None,
    month: Optional[str] = None,
    db: AsyncIOMotorDatabase = Depends(get_database),
    _admin = Depends(require_permission("payroll.calculate", resource_context_provider=company_context))
):
    from app.employee.repositories.employee_repository import EmployeeRepository
    
    cycle = None
    if payrollCycleId:
        cycle = await db.payroll_cycles.find_one({"_id": ObjectId(payrollCycleId)})
        
    emp_repo = EmployeeRepository(db)
    employees = await emp_repo.get_company_employees(
        company_id=companyId, 
        branch_id=branchId, 
        cycle_start=cycle.get("startDate") if cycle else None, 
        cycle_end=cycle.get("endDate") if cycle else None
    )
    employee_ids = [e["employeeId"] for e in employees]
    
    query = {
        "employeeId": {"$in": employee_ids},
        "deletedAt": None,
        "status": {"$in": ["PAYROLL_ELIGIBLE", "PAYROLL_INCLUDED"]}
    }
    if payrollCycleId:
        query["payrollCycleId"] = payrollCycleId
        
    claims = await db.reimbursement_claims.find(query).to_list(length=5000)
    
    # Map with employee details
    emp_map = {e["employeeId"]: e for e in employees}
    
    result = []
    for c in claims:
        emp = emp_map.get(c["employeeId"], {})
        c["_id"] = str(c["_id"])
        c["employeeName"] = f"{emp.get('firstName', '')} {emp.get('lastName', '')}".strip()
        c["employeeCode"] = emp.get("employeeCode")
        c["branchId"] = emp.get("branchId")
        result.append(c)
        
    # Also fetch Salary Components marked as isReimbursement=True
    reimb_components = await db.salary_components.find({"isReimbursement": True, "isActive": True, "deletedAt": None}).to_list(length=1000)
    reimb_comp_ids = [str(c["_id"]) for c in reimb_components]
    reimb_comp_map = {str(c["_id"]): c for c in reimb_components}
    
    if reimb_comp_ids and employee_ids:
        # Fetch active assigned components for these employees
        # Assuming we just fetch the active ones
        assigned = await db.employee_salary_components.find({
            "employeeId": {"$in": employee_ids},
            "componentId": {"$in": reimb_comp_ids},
            "isActive": True
        }).to_list(length=5000)
        
        for a in assigned:
            emp = emp_map.get(a["employeeId"], {})
            comp_def = reimb_comp_map.get(a["componentId"])
            if not comp_def:
                continue
                
            result.append({
                "_id": str(a["_id"]),
                "employeeId": a["employeeId"],
                "employeeName": f"{emp.get('firstName', '')} {emp.get('lastName', '')}".strip(),
                "employeeCode": emp.get("employeeCode"),
                "branchId": emp.get("branchId"),
                "claimType": "Incentive",
                "description": comp_def.get("name"),
                "claimedAmount": a.get("monthlyAmount", 0.0),
                "calculatedAmount": a.get("monthlyAmount", 0.0),
                "status": "PAYROLL_ELIGIBLE"
            })

    return result

# 2.5 SALARY COMPONENTS
@router.get("/salary-components")
async def get_salary_components(
    db: AsyncIOMotorDatabase = Depends(get_database),
    _admin = Depends(require_permission("payroll.calculate", resource_context_provider=company_context))
):
    components = await db.salary_components.find({"isActive": True, "deletedAt": None}).to_list(length=1000)
    for c in components:
        c["_id"] = str(c["_id"])
    return components

# 3. DEDUCTIONS (GET)
@router.get("/deductions")
async def get_deductions(
    companyId: str,
    branchId: Optional[str] = None,
    payrollCycleId: Optional[str] = None,
    month: Optional[str] = Query(None, description="YYYY-MM"),
    db: AsyncIOMotorDatabase = Depends(get_database),
    _admin = Depends(require_permission("payroll.calculate", resource_context_provider=company_context))
):

    query = {"companyId": companyId, "status": "Active", "deletedAt": None, "isCurrent": True}
    if branchId:
        query["branchId"] = branchId
    if payrollCycleId:
        query["payrollCycleId"] = payrollCycleId
    elif month:
        query["payrollPeriod"] = month
        
    deductions = await db.manual_payroll_adjustments.find(query).to_list(length=5000)
    
    # Fetch employees for mapping
    employee_ids = list(set([d["employeeId"] for d in deductions]))
    if not employee_ids:
        return []
        
    employees = await db.employees.find({"employeeId": {"$in": employee_ids}, "isCurrent": True}).to_list(length=1000)
    emp_map = {e["employeeId"]: e for e in employees}
    
    result = []
    for d in deductions:
        emp = emp_map.get(d["employeeId"], {})
        d["_id"] = str(d["_id"])
        d["employeeName"] = f"{emp.get('firstName', '')} {emp.get('lastName', '')}".strip()
        d["employeeCode"] = emp.get("employeeCode")
        result.append(d)
        
    return result

# 4. DEDUCTIONS (POST)
@router.post("/deductions")
async def create_deduction(
    payload: ManualPayrollAdjustment,
    db: AsyncIOMotorDatabase = Depends(get_database),
    current_user: dict = Depends(get_current_user),
    _admin = Depends(require_permission("payroll.calculate", resource_context_provider=company_context))
):
        
    # Check cycle status
    if payload.payrollCycleId:
        run = await db.payroll_runs.find_one({"cycleId": payload.payrollCycleId, "companyId": payload.companyId})
        if run and run.get("status") in ["CALCULATED", "PUBLISHED"]:
            raise HTTPException(status_code=400, detail="Cannot modify deductions for a calculated or published cycle.")

    payload.createdBy = current_user.get("employeeId")
    
    doc = payload.model_dump(by_alias=True, exclude_none=True)
    res = await db.manual_payroll_adjustments.insert_one(doc)
    doc["_id"] = str(res.inserted_id)
    return doc

# 4.5 DEDUCTIONS (PUT)
@router.put("/deductions/{deduction_id}")
async def update_deduction(
    deduction_id: str,
    payload: ManualPayrollAdjustment,
    db: AsyncIOMotorDatabase = Depends(get_database),
    current_user: dict = Depends(get_current_user),
    _admin = Depends(require_permission("payroll.calculate", resource_context_provider=deduction_context))
):
    doc = await db.manual_payroll_adjustments.find_one({"_id": ObjectId(deduction_id)})
    if not doc:
        raise HTTPException(status_code=404, detail="Not found")

    cycle_id = doc.get("payrollCycleId")
    if cycle_id:
        run = await db.payroll_runs.find_one({"cycleId": cycle_id, "companyId": doc.get("companyId")})
        if run and run.get("status") in ["CALCULATED", "PUBLISHED"]:
            raise HTTPException(status_code=400, detail="Cannot modify deductions for a calculated or published cycle.")

    # Archive old
    await db.manual_payroll_adjustments.update_one(
        {"_id": ObjectId(deduction_id)},
        {"$set": {
            "status": "Archived", 
            "isCurrent": False,
            "updatedAt": datetime.utcnow(),
            "updatedBy": current_user.get("employeeId")
        }}
    )

    # Insert new version
    payload.version = doc.get("version", 1) + 1
    payload.isCurrent = True
    payload.originalAdjustmentId = doc.get("originalAdjustmentId") or str(doc["_id"])
    payload.createdBy = doc.get("createdBy")
    payload.createdAt = doc.get("createdAt")
    payload.updatedBy = current_user.get("employeeId")
    payload.updatedAt = datetime.utcnow()

    new_doc = payload.model_dump(by_alias=True, exclude_none=True)
    new_doc.pop("_id", None)
    res = await db.manual_payroll_adjustments.insert_one(new_doc)
    new_doc["_id"] = str(res.inserted_id)
    return new_doc

# 5. DEDUCTIONS (DELETE)
@router.delete("/deductions/{deduction_id}")
async def delete_deduction(
    deduction_id: str,
    db: AsyncIOMotorDatabase = Depends(get_database),
    current_user: dict = Depends(get_current_user),
    _admin = Depends(require_permission("payroll.calculate", resource_context_provider=deduction_context))
):
    doc = await db.manual_payroll_adjustments.find_one({"_id": ObjectId(deduction_id)})
    if not doc:
        raise HTTPException(status_code=404, detail="Not found")
        
    cycle_id = doc.get("payrollCycleId")
    if cycle_id:
        run = await db.payroll_runs.find_one({"cycleId": cycle_id, "companyId": doc.get("companyId")})
        if run and run.get("status") in ["CALCULATED", "PUBLISHED"]:
            raise HTTPException(status_code=400, detail="Cannot modify deductions for a calculated or published cycle.")
            
    await db.manual_payroll_adjustments.update_one(
        {"_id": ObjectId(deduction_id)},
        {"$set": {"status": "Deleted", "isCurrent": False, "deletedAt": datetime.utcnow(), "updatedBy": current_user.get("employeeId")}}
    )
    return {"success": True}

# 6. CALCULATE PAYROLL
@router.post("/calculate/{cycle_id}")
async def calculate_payroll_for_company(
    cycle_id: str,
    company_id: str = Body(..., embed=True),
    db: AsyncIOMotorDatabase = Depends(get_database),
    current_user: dict = Depends(get_current_user),
    _admin = Depends(require_permission("payroll.calculate", resource_context_provider=cycle_context))
):
    from app.employee.repositories.employee_repository import EmployeeRepository
    
    cycle = await db.payroll_cycles.find_one({"_id": ObjectId(cycle_id)})
    if not cycle:
        raise HTTPException(status_code=404, detail="Cycle not found")
        
    processor = PayrollProcessor(db)
    emp_repo = EmployeeRepository(db)
    
    employees = await emp_repo.get_company_employees(
        company_id=company_id, 
        cycle_start=cycle.get("startDate"), 
        cycle_end=cycle.get("endDate")
    )
    
    results = []
    errors = []
    
    for emp in employees:
        try:
            # We recalculate everything. If existing, it overwrites (creates new version).
            res = await processor.process_employee(
                cycle_id=cycle_id,
                employee_id=emp["employeeId"],
                company_id=company_id,
                recalculated_by=current_user.get("employeeId"),
                reason="Admin Batch Calculation"
            )
            results.append(emp["employeeId"])
        except Exception as e:
            errors.append({"employeeId": emp["employeeId"], "error": str(e)})
            
    # Update run status if needed
    await db.payroll_runs.update_one(
        {"cycleId": cycle_id, "companyId": company_id},
        {"$set": {"status": "CALCULATED", "updatedAt": datetime.utcnow()}}
    )
            
    return {"success": len(results), "errors": errors}

# 7. REPORTS: SALARY BREAKDOWN
@router.get("/reports/salary/{cycle_id}")
async def get_salary_report(
    cycle_id: str,
    companyId: str,
    branchId: Optional[str] = None,
    db: AsyncIOMotorDatabase = Depends(get_database),
    _admin = Depends(require_permission("payroll.calculate", resource_context_provider=cycle_context))
):
        
    # Aggregate payrolls
    pipeline = [
        {"$match": {"cycleId": cycle_id, "isActive": True}},
        {
            "$lookup": {
                "from": "employees",
                "let": {"empId": "$employeeId"},
                "pipeline": [
                    {"$match": {"$expr": {"$and": [{"$eq": ["$employeeId", "$$empId"]}, {"$eq": ["$isCurrent", True]}]}}}
                ],
                "as": "employee"
            }
        },
        {"$unwind": "$employee"},
        {"$match": {"employee.companyId": companyId}}
    ]
    if branchId:
        pipeline.append({"$match": {"employee.branchId": branchId}})
        
    payrolls = await db.payrolls.aggregate(pipeline).to_list(length=1000)
    
    for p in payrolls:
        p["_id"] = str(p["_id"])
        # Fetch line items
        line_items = await db.payroll_line_items.find({"payrollId": p["_id"]}).to_list(length=1000)
        p["lineItems"] = [{
            "componentId": li["componentId"], "amount": li["amount"],
            "type": li["itemType"], "desc": li["description"],
            "reimbursementClaimId": li.get("reimbursementClaimId"),
            "reimbursementRevision": li.get("reimbursementRevision"),
        } for li in line_items]
        p["employeeName"] = f"{p['employee'].get('firstName', '')} {p['employee'].get('lastName', '')}".strip()
        p["employeeCode"] = p['employee'].get('employeeCode')
        p["branchId"] = p['employee'].get('branchId')
        del p["employee"]
        
    return payrolls

# 8. REPORTS: PF BREAKDOWN
@router.get("/reports/pf/{cycle_id}")
async def get_pf_report(
    cycle_id: str,
    companyId: str,
    branchId: Optional[str] = None,
    db: AsyncIOMotorDatabase = Depends(get_database),
    _admin = Depends(require_permission("payroll.calculate", resource_context_provider=cycle_context))
):
    # Enforces same rules, returning the PF math specifically
    pipeline = [
        {"$match": {"cycleId": cycle_id, "isActive": True}},
        {
            "$lookup": {
                "from": "employees",
                "let": {"empId": "$employeeId"},
                "pipeline": [
                    {"$match": {"$expr": {"$and": [{"$eq": ["$employeeId", "$$empId"]}, {"$eq": ["$isCurrent", True]}]}}}
                ],
                "as": "employee"
            }
        },
        {"$unwind": "$employee"},
        {"$match": {"employee.companyId": companyId}}
    ]
    if branchId:
        pipeline.append({"$match": {"employee.branchId": branchId}})
        
    payrolls = await db.payrolls.aggregate(pipeline).to_list(length=1000)
    
    result = []
    for p in payrolls:
        snap = p.get("payloadSnapshot", {})
        pf = snap.get("pfCalculation", {})
        result.append({
            "employeeId": p["employeeId"],
            "employeeName": f"{p['employee'].get('firstName', '')} {p['employee'].get('lastName', '')}".strip(),
            "employeeCode": p['employee'].get('employeeCode'),
            "branchId": p['employee'].get('branchId'),
            "pfGross": snap.get("pfGross", 0.0),
            "epfEmployee": pf.get("employeePf", 0.0),
            "epfEmployer": pf.get("employerPf", 0.0),
            "epsEmployer": pf.get("employerPension", 0.0),
            "edli": pf.get("edli", 0.0),
            "adminCharges": pf.get("adminCharges", 0.0),
            "totalEpf": pf.get("employeePf", 0.0) + pf.get("employerPf", 0.0) + pf.get("employerPension", 0.0)
        })
    return result

# 9. REPORTS: ESI BREAKDOWN
@router.get("/reports/esi/{cycle_id}")
async def get_esi_report(
    cycle_id: str,
    companyId: str,
    branchId: Optional[str] = None,
    db: AsyncIOMotorDatabase = Depends(get_database),
    _admin = Depends(require_permission("payroll.calculate", resource_context_provider=cycle_context))
):
    pipeline = [
        {"$match": {"cycleId": cycle_id, "isActive": True}},
        {
            "$lookup": {
                "from": "employees",
                "let": {"empId": "$employeeId"},
                "pipeline": [
                    {"$match": {"$expr": {"$and": [{"$eq": ["$employeeId", "$$empId"]}, {"$eq": ["$isCurrent", True]}]}}}
                ],
                "as": "employee"
            }
        },
        {"$unwind": "$employee"},
        {"$match": {"employee.companyId": companyId}}
    ]
    if branchId:
        pipeline.append({"$match": {"employee.branchId": branchId}})
        
    payrolls = await db.payrolls.aggregate(pipeline).to_list(length=1000)
    
    result = []
    for p in payrolls:
        snap = p.get("payloadSnapshot", {})
        esi = snap.get("esiCalculation", {})
        result.append({
            "employeeId": p["employeeId"],
            "employeeName": f"{p['employee'].get('firstName', '')} {p['employee'].get('lastName', '')}".strip(),
            "employeeCode": p['employee'].get('employeeCode'),
            "branchId": p['employee'].get('branchId'),
            "esiGross": snap.get("esiGross", 0.0),
            "employeeEsi": esi.get("employeeEsi", 0.0),
            "employerEsi": esi.get("employerEsi", 0.0),
            "totalEsi": esi.get("employeeEsi", 0.0) + esi.get("employerEsi", 0.0)
        })
    return result

# 9.5 REPORTS: BRANCH SUMMARY
@router.get("/reports/branch-summary/{cycle_id}")
async def get_branch_summary(
    cycle_id: str,
    companyId: str,
    branchId: Optional[str] = None,
    db: AsyncIOMotorDatabase = Depends(get_database),
    _admin = Depends(require_permission("payroll.calculate", resource_context_provider=cycle_context))
):
    match_stage = {"cycleId": cycle_id, "isActive": True, "companyId": companyId}
    if branchId:
        match_stage["branchId"] = branchId

    pipeline = [
        {"$match": match_stage},
        {
            "$group": {
                "_id": "$branchId",
                "employeeCount": {"$sum": 1},
                "gross": {"$sum": "$grossEarnings"},
                "reimbursement": {"$sum": "$reimbursementAmount"},
                "pf": {"$sum": "$pfAmount"},
                "esi": {"$sum": "$esiAmount"},
                "tds": {"$sum": "$ptAmount"},
                "otherDeductions": {"$sum": {"$subtract": ["$grossDeductions", {"$add": ["$pfAmount", "$esiAmount", "$ptAmount"]}]}},
                "netPay": {"$sum": "$netPay"}
            }
        },
        # Convert string _id to ObjectId if possible for lookup against branchs._id
        {
            "$addFields": {
                "branchObjId": {
                    "$cond": {
                        "if": {
                            "$and": [
                                {"$ne": ["$_id", None]},
                                {"$eq": [{"$strLenCP": {"$ifNull": ["$_id", ""]}}, 24]}
                            ]
                        },
                        "then": {"$toObjectId": "$_id"},
                        "else": None
                    }
                }
            }
        },
        {
            "$lookup": {
                "from": "branchs",
                "let": {"bIdStr": "$_id", "bObjId": "$branchObjId"},
                "pipeline": [
                    {
                        "$match": {
                            "$expr": {
                                "$or": [
                                    {"$eq": ["$_id", "$$bObjId"]},
                                    {"$eq": ["$_id", "$$bIdStr"]},
                                    {"$eq": ["$code", "$$bIdStr"]}
                                ]
                            }
                        }
                    }
                ],
                "as": "branchInfo"
            }
        }
    ]
    
    aggr = await db.payrolls.aggregate(pipeline).to_list(length=100)
    
    branches_res = []
    total = {
        "employeeCount": 0, "gross": 0.0, "reimbursement": 0.0,
        "pf": 0.0, "esi": 0.0, "tds": 0.0, "otherDeductions": 0.0, "netPay": 0.0
    }
    
    for row in aggr:
        b_name = row["branchInfo"][0]["name"] if row.get("branchInfo") and len(row["branchInfo"]) > 0 else row["_id"] or "Unknown"
        b_summary = {
            "branchId": row["_id"],
            "branchName": b_name,
            "employeeCount": row["employeeCount"],
            "gross": row["gross"],
            "reimbursement": row["reimbursement"],
            "pf": row["pf"],
            "esi": row["esi"],
            "tds": row["tds"],
            "otherDeductions": row["otherDeductions"],
            "netPay": row["netPay"]
        }
        branches_res.append(b_summary)
        
        total["employeeCount"] += row["employeeCount"]
        total["gross"] += row["gross"]
        total["reimbursement"] += row["reimbursement"]
        total["pf"] += row["pf"]
        total["esi"] += row["esi"]
        total["tds"] += row["tds"]
        total["otherDeductions"] += row["otherDeductions"]
        total["netPay"] += row["netPay"]

    return {"branches": branches_res, "companyTotal": total}

# 10. PUBLISH
@router.post("/publish/{cycle_id}")
async def publish_payroll(
    cycle_id: str,
    company_id: str = Body(..., embed=True),
    db: AsyncIOMotorDatabase = Depends(get_database),
    current_user: dict = Depends(get_current_user),
    _admin = Depends(require_permission("payroll.publish", resource_context_provider=cycle_context))
):
    payslip_service = PayslipService(db)
    
    try:
        success = await payslip_service.publish_payslips(cycle_id, company_id)
        return {"success": success, "errors": []}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


from app.payroll.services.statutory_export_service import StatutoryExportService
from fastapi import Response

@router.get("/export/pf/{payroll_run_id}")
async def export_pf(
    payroll_run_id: str,
    db: AsyncIOMotorDatabase = Depends(get_database),
    current_user: dict = Depends(get_current_user),
    _admin = Depends(require_permission("payroll.calculate")) 
):
    try:
        service = StatutoryExportService(db)
        content_bytes, filename = await service.export_pf(payroll_run_id, current_user.get("empId"))

        return Response(
            content=content_bytes,
            media_type="text/plain",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'}
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/export/esi/{payroll_run_id}")
async def export_esi(
    payroll_run_id: str,
    db: AsyncIOMotorDatabase = Depends(get_database),
    current_user: dict = Depends(get_current_user),
    _admin = Depends(require_permission("payroll.calculate"))
):
    raise HTTPException(status_code=501, detail="ESIC format specification is missing. Expected precise column structure from Revenue Manual cannot be verified.")
