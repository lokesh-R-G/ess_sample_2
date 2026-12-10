from datetime import datetime
from typing import Optional, List, Dict, Any
from bson import ObjectId
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.domain_models import Payroll, PayrollCycle, PayrollLineItem, PFRule, ESIRule, ProfessionalTaxSlab
from app.payroll.services.lop_aggregator import LopAggregator
from app.payroll.services.payroll_calculation_service import PayrollCalculationEngine
from app.salary.repositories.employee_salary_component_repository import EmployeeSalaryComponentRepository
from app.payroll.repositories.pf_rule_repository import PFRuleRepository
from app.payroll.repositories.esi_rule_repository import ESIRuleRepository
from app.reimbursement.repositories.claim_identity import resolve_claim_by_id

class PayrollProcessor:
    def __init__(self, db: AsyncIOMotorDatabase):
        self.db = db
        self.salary_repo = EmployeeSalaryComponentRepository(db)
        self.pf_repo = PFRuleRepository(db)
        self.esi_repo = ESIRuleRepository(db)

    async def _calculate_core(self, employee_id: str, start_date: datetime, end_date: datetime, cycle_id: Optional[str] = None, company_id: Optional[str] = None) -> dict:
        from app.payroll.services.payroll_input_builder import PayrollInputBuilder
        
        builder = PayrollInputBuilder(self.db)
        payroll_input = await builder.build(
            employee_id=employee_id,
            start_date=start_date,
            end_date=end_date,
            cycle_id=cycle_id,
            company_id=company_id,
        )
        
        emp_choice = payroll_input.empChoice
        pf_rule = payroll_input.pfRule
        esi_rule = payroll_input.esiRule
        pt_slabs = payroll_input.ptSlabs
        structure_components = payroll_input.components
        
        from app.payroll.services.lop_aggregator import LopAggregationResult
        lop_dict = payroll_input.lopBreakdown or {}
        lop_result = LopAggregationResult(
            totalLopDays=payroll_input.lopDays,
            leaveLopDays=lop_dict.get('leaveLopDays', 0.0),
            permissionLopDays=lop_dict.get('permissionLopDays', 0.0),
            lateLopDays=lop_dict.get('lateLopDays', 0.0),
            earlyOutLopDays=lop_dict.get('earlyOutLopDays', 0.0),
            absenceLopDays=lop_dict.get('absenceLopDays', 0.0),
            otherLopDays=lop_dict.get('otherLopDays', 0.0),
            payableDays=lop_dict.get('payableDays', 0.0),
            workingDays=lop_dict.get('workingDays', 30.0),
            breakdown=lop_dict.get('breakdown', [])
        )

        # 4. Calculation Math
        total_gross = PayrollCalculationEngine.calculateGross(structure_components)
        working_days = payroll_input.workingDays
        
        monthly_gross = PayrollCalculationEngine.calculateMonthlyGross(
            total_gross, 
            payroll_input.salaryDivisor, 
            lop_result.totalLopDays,
            payroll_input.roundOffMethod
        )
        prorated_components = PayrollCalculationEngine.splitSalaryComponents(monthly_gross, structure_components)

        # Merge Manual Earnings AFTER proration to bypass LOP
        manual_earnings = getattr(payroll_input, "manualEarningRecords", [])
        total_manual_earnings = getattr(payroll_input, "manualEarningsTotal", 0.0)
        
        for me in manual_earnings:
            # Reconstruct component format for engine consumption
            me_copy = me.copy()
            me_copy["monthlyAmount"] = me.get("amount", 0.0)
            me_copy["proratedAmount"] = me.get("amount", 0.0)
            prorated_components.append(me_copy)
            
        monthly_gross += total_manual_earnings

        pf_gross = PayrollCalculationEngine.calculatePfGross(prorated_components, pf_rule)
        esi_gross = PayrollCalculationEngine.calculateEsiGross(prorated_components)
        
        pf_result = PayrollCalculationEngine.calculatePf(pf_gross, pf_rule, emp_choice)
        esi_result = PayrollCalculationEngine.calculateEsi(esi_gross, esi_rule)
        
        # We need gender for PT, default to Any if missing
        gender = "Any"
        pt = PayrollCalculationEngine.calculateProfessionalTax(monthly_gross, pt_slabs, gender)

        reimbursements = payroll_input.reimbursementRecords
        total_reimbursements = payroll_input.reimbursementsTotal

        manual_deductions = payroll_input.manualDeductionRecords
        total_manual_deductions = payroll_input.manualDeductionsTotal

        # total_deductions must include statutory and manual
        statutory_deductions = PayrollCalculationEngine.calculateEmployeeDeduction(pf_result, esi_result, pt)
        total_deductions = statutory_deductions + total_manual_deductions
        net_pay = PayrollCalculationEngine.calculateTakeHome(monthly_gross, statutory_deductions) + total_reimbursements - total_manual_deductions

        return {
            "prorated_components": prorated_components,
            "lop_result": lop_result,
            "pf_result": pf_result,
            "esi_result": esi_result,
            "pt": pt,
            "working_days": working_days,
            "pf_gross": pf_gross,
            "esi_gross": esi_gross,
            "emp_choice": emp_choice,
            "reimbursements": reimbursements,
            "total_reimbursements": total_reimbursements,
            "reimbursement_review_issues": payroll_input.reimbursementReviewIssues,
            "manual_deductions": manual_deductions,
            "total_manual_deductions": total_manual_deductions,
            "leave_balances": payroll_input.leaveBalances,
            "total_deductions": total_deductions,
            "monthly_gross": monthly_gross,
            "net_pay": net_pay,
            "salary_divisor": payroll_input.salaryDivisor,
            "salary_calculation_method": payroll_input.salaryCalculationMethod,
            "round_off_method": payroll_input.roundOffMethod
        }

    async def calculate_employee_preview(self, employee_id: str, start_date: datetime, end_date: datetime) -> dict:
        """
        Dynamically calculate employee earnings preview without persisting records.
        """
        core = await self._calculate_core(employee_id, start_date, end_date)

        # 6. Build Snapshot (Do NOT persist)
        snapshot = {
            "components": core["prorated_components"],
            "lopBreakdown": core["lop_result"].model_dump(),
            "pfCalculation": core["pf_result"],
            "esiCalculation": core["esi_result"],
            "ptAmount": core["pt"],
            "workingDays": core["working_days"],
            "pfGross": core["pf_gross"],
            "esiGross": core["esi_gross"],
            "statutoryChoice": core["emp_choice"],
            "reimbursementsTotal": core["total_reimbursements"],
            "reimbursementIds": [r.get("claimId") or r.get("id") for r in core["reimbursements"]],
            "reimbursementItems": [
                {"claimId": r.get("claimId") or r.get("id"), "revision": r.get("revision", 0), "amount": r.get("approvedAmount")}
                for r in core["reimbursements"]
            ],
            "reimbursementReviewIssues": core["reimbursement_review_issues"],
            "manualDeductionsTotal": core["total_manual_deductions"],
            "manualDeductions": core["manual_deductions"],
            "leaveBalances": core["leave_balances"],
            "calculatedAt": datetime.utcnow().isoformat(),
            "grossEarnings": core["monthly_gross"],
            "grossDeductions": core["total_deductions"],
            "netPay": core["net_pay"],
            "salaryDivisor": core["salary_divisor"],
            "salaryCalculationMethod": core["salary_calculation_method"],
            "roundOffMethod": core["round_off_method"]
        }
        return snapshot

    async def process_employee(self, cycle_id: str, employee_id: str, company_id: str, recalculated_by: Optional[str] = None, reason: Optional[str] = None) -> Payroll:
        # Fetch cycle
        cycle_doc = await self.db.payroll_cycles.find_one({"_id": ObjectId(cycle_id)})
        if not cycle_doc:
            raise ValueError("Cycle not found")
        cycle = PayrollCycle(**{**cycle_doc, "_id": str(cycle_doc["_id"])})

        core = await self._calculate_core(employee_id, cycle.startDate, cycle.endDate, cycle_id, company_id)
        
        # Fetch Employee Details
        emp_doc = await self.db.employees.find_one({"employeeId": employee_id, "isCurrent": True})
        if not emp_doc:
            raise ValueError(f"Employee {employee_id} not found")
            
        emp_company_id = emp_doc.get("companyId", company_id)
        emp_code = emp_doc.get("employeeCode")

        # Resolve Branch from employee_employment_histories applicable to cycle dates
        branch_id = emp_doc.get("branchId")
        if not branch_id:
            # Query temporal employment history for the cycle period
            hist = await self.db.employee_employment_histories.find_one(
                {
                    "employeeId": employee_id,
                    "deletedAt": None,
                    "effectiveFrom": {"$lte": cycle.endDate},
                    "$or": [
                        {"effectiveTo": None},
                        {"effectiveTo": {"$gte": cycle.startDate}}
                    ]
                },
                sort=[("effectiveFrom", -1), ("version", -1)]
            )
            if not hist:
                # Fallback to current employment history
                hist = await self.db.employee_employment_histories.find_one(
                    {
                        "employeeId": employee_id,
                        "isCurrent": True,
                        "deletedAt": None
                    }
                )
            if hist:
                branch_id = hist.get("branchId")
                if hist.get("companyId"):
                    emp_company_id = hist.get("companyId")
        
        # Unpack core
        prorated_components = core["prorated_components"]
        pf_result = core["pf_result"]
        esi_result = core["esi_result"]
        pt = core["pt"]
        monthly_gross = core["monthly_gross"]
        total_deductions = core["total_deductions"]
        net_pay = core["net_pay"]
        reimbursements = core["reimbursements"]
        manual_deductions = core["manual_deductions"]

        # 5. Handle Immutability and Recalculation
        # 6. Build Snapshot
        snapshot = {
            "components": prorated_components,
            "lopBreakdown": core["lop_result"].model_dump(),
            "pfCalculation": pf_result,
            "esiCalculation": esi_result,
            "ptAmount": pt,
            "workingDays": core["working_days"],
            "pfGross": core["pf_gross"],
            "esiGross": core["esi_gross"],
            "statutoryChoice": core["emp_choice"],
            "recalculatedBy": recalculated_by,
            "recalculationReason": reason,
            "reimbursementsTotal": core["total_reimbursements"],
            "manualDeductionsTotal": core["total_manual_deductions"],
            "reimbursementItems": [
                {"claimId": r.get("claimId") or r.get("id"), "revision": r.get("revision", 0), "amount": r["approvedAmount"]}
                for r in reimbursements
            ],
            "reimbursementReviewIssues": core["reimbursement_review_issues"],
            "manualDeductions": core["manual_deductions"],
            "leaveBalances": core["leave_balances"],
            "calculatedAt": datetime.utcnow().isoformat(),
            "salaryDivisor": core["salary_divisor"],
            "salaryCalculationMethod": core["salary_calculation_method"],
            "roundOffMethod": core["round_off_method"]
        }

        async def persist(session):
            session_args = {"session": session}
            if reimbursements and not recalculated_by:
                raise ValueError("An identified payroll actor is required to audit reimbursement inclusion.")
            run = await self.db.payroll_runs.find_one(
                {"cycleId": cycle_id, "companyId": company_id}, **session_args,
            )
            if run:
                run_status = run.get("status")
                if run_status in {"FINALIZED", "PUBLISHED", "EXPORTED", "CLOSED"}:
                    raise ValueError("Finalized payroll cannot be recalculated.")
                if run_status not in {"PROCESSING", "ADMIN_REVIEW", "ATTENDANCE_FINALIZED", "CALCULATED"}:
                    raise ValueError(f"Payroll run in {run_status} cannot persist this calculation.")
                run_update = await self.db.payroll_runs.update_one(
                    {"_id": run["_id"], "status": run_status},
                    {"$inc": {"reimbursementInclusionRevision": 1}, "$set": {"updatedAt": datetime.utcnow()}},
                    **session_args,
                )
                if run_update.matched_count != 1:
                    raise ValueError("Payroll run changed concurrently; retry calculation.")
                pending_claim_ids = list(
                    (run.get("calculationSummary") or {}).get("reimbursementRecalcRequired") or []
                )
                if run_status == "ADMIN_REVIEW" and pending_claim_ids:
                    recalculated_claims = await self.db.reimbursement_claims.find(
                        {
                            "employeeId": employee_id,
                            "$or": [
                                {"claimId": {"$in": pending_claim_ids}},
                                {"id": {"$in": pending_claim_ids}},
                            ],
                        },
                        {"claimId": 1, "id": 1},
                        **session_args,
                    ).to_list(length=5000)
                    recalculated_ids = {
                        claim.get("claimId") or claim.get("id") for claim in recalculated_claims
                    }
                    remaining_claim_ids = [
                        claim_id for claim_id in pending_claim_ids if claim_id not in recalculated_ids
                    ]
                    if remaining_claim_ids:
                        await self.db.payroll_runs.update_one(
                            {"_id": run["_id"], "status": run_status},
                            {"$set": {"calculationSummary.reimbursementRecalcRequired": remaining_claim_ids}},
                            **session_args,
                        )
                    else:
                        await self.db.payroll_runs.update_one(
                            {"_id": run["_id"], "status": run_status},
                            {"$unset": {"calculationSummary.reimbursementRecalcRequired": ""}},
                            **session_args,
                        )
            elif reimbursements:
                raise ValueError("Payroll run is required before reimbursement inclusion.")

            current_payroll_doc = await self.db.payrolls.find_one({
                "cycleId": cycle_id,
                "companyId": emp_company_id,
                "employeeId": employee_id,
                "isActive": True,
            }, **session_args)
            version = 1
            previous_version_id = None
            if current_payroll_doc:
                if not recalculated_by:
                    raise ValueError("Payroll already calculated for this employee in this cycle. Explicit recalculation required.")
                invalidated = await self.db.payrolls.update_one(
                    {"_id": current_payroll_doc["_id"], "isActive": True},
                    {"$set": {"isActive": False}},
                    **session_args,
                )
                if invalidated.matched_count != 1:
                    raise ValueError("Active payroll version changed concurrently; retry calculation.")
                version = current_payroll_doc.get("version", 1) + 1
                previous_version_id = str(current_payroll_doc["_id"])

            payroll = Payroll(
                cycleId=cycle_id,
                companyId=emp_company_id,
                branchId=branch_id,
                payrollCode=cycle.name,
                employeeId=employee_id,
                employeeCode=emp_code,
                grossEarnings=monthly_gross,
                grossDeductions=total_deductions,
                netPay=net_pay,
                pfAmount=pf_result.get("employeePf", 0.0) + pf_result.get("employerPf", 0.0),
                esiAmount=esi_result.get("employeeEsi", 0.0) + esi_result.get("employerEsi", 0.0),
                ptAmount=pt,
                reimbursementAmount=core["total_reimbursements"],
                lopDays=core["lop_result"].totalLopDays,
                status="Generated",
                version=version,
                isActive=True,
                previousVersionId=previous_version_id,
                recalculatedBy=recalculated_by,
                recalculationReason=reason,
                calculatedAt=datetime.utcnow(),
                payloadSnapshot=snapshot,
            )
            result = await self.db.payrolls.insert_one(
                payroll.model_dump(by_alias=True, exclude_none=True), **session_args,
            )
            payroll.id = str(result.inserted_id)

            line_items = []
            for comp in prorated_components:
                line_items.append(PayrollLineItem(
                    payrollId=payroll.id, componentId=comp["_id"], itemType="Earning",
                    amount=comp.get("proratedAmount", comp.get("monthlyAmount", 0.0)), description=comp.get("name"),
                ).model_dump(by_alias=True, exclude_none=True))
            if pf_result["employeePf"] > 0:
                line_items.append(PayrollLineItem(payrollId=payroll.id, componentId="pf", itemType="Deduction", amount=pf_result["employeePf"], description="Employee PF").model_dump(by_alias=True, exclude_none=True))
            if esi_result["employeeEsi"] > 0:
                line_items.append(PayrollLineItem(payrollId=payroll.id, componentId="esi", itemType="Deduction", amount=esi_result["employeeEsi"], description="Employee ESI").model_dump(by_alias=True, exclude_none=True))
            if pt > 0:
                line_items.append(PayrollLineItem(payrollId=payroll.id, componentId="pt", itemType="Deduction", amount=pt, description="Professional Tax").model_dump(by_alias=True, exclude_none=True))
            for item in reimbursements:
                claim_id = item.get("claimId") or item.get("id")
                resolved = await resolve_claim_by_id(self.db, claim_id, session=session)
                if resolved.get("_id") != item["_id"]:
                    raise ValueError("Payroll reimbursement identity changed or is ambiguous.")
                line_items.append(PayrollLineItem(
                    payrollId=payroll.id,
                    componentId=f"reimb_{claim_id}",
                    itemType="Earning",
                    amount=item["approvedAmount"],
                    description=f"Reimbursement: {item.get('claimType', 'General')}",
                    reimbursementClaimId=claim_id,
                    reimbursementRevision=item.get("revision", 0),
                ).model_dump(by_alias=True, exclude_none=True))
            for deduction in manual_deductions:
                line_items.append(PayrollLineItem(
                    payrollId=payroll.id,
                    componentId=f"manual_deduct_{deduction['_id']}",
                    itemType="Deduction",
                    amount=deduction.get("amount", 0.0),
                    description=f"Deduction: {deduction.get('deductionType', 'Manual')}",
                ).model_dump(by_alias=True, exclude_none=True))
            if line_items:
                await self.db.payroll_line_items.insert_many(line_items, **session_args)

            for item in reimbursements:
                revision = item.get("revision", 0)
                previous_claim_status = item.get("status")
                result = await self.db.reimbursement_claims.update_one(
                    {
                        "_id": item["_id"],
                        "status": item.get("status"),
                        "payrollCycleId": cycle_id,
                        "revision": revision,
                        "managerApprovedRevision": revision,
                        "accountsApprovedRevision": revision,
                        "approvedAmount": item["approvedAmount"],
                        "companyIdAtExpense": company_id,
                    },
                    {"$set": {
                        "status": "PAYROLL_INCLUDED",
                        "payrollStatus": "INCLUDED",
                        "payrollInclusionActive": True,
                        "payrollIncludedAmount": item["approvedAmount"],
                        "payrollIncludedRevision": revision,
                        "payrollIncludedPayrollId": payroll.id,
                    }},
                    **session_args,
                )
                if result.matched_count != 1:
                    raise ValueError("Reimbursement approval changed during payroll calculation; calculation rolled back.")
                await self.db.reimbursement_audit_logs.insert_one({
                    "claimId": item.get("claimId") or item.get("id"),
                    "employeeId": employee_id,
                    "companyId": company_id,
                    "actorId": recalculated_by,
                    "actorRole": "Payroll",
                    "action": "PAYROLL_INCLUDED",
                    "previousStatus": previous_claim_status,
                    "newStatus": "PAYROLL_INCLUDED",
                    "revision": revision,
                    "previousAmount": item.get("payrollIncludedAmount"),
                    "newAmount": item["approvedAmount"],
                    "payrollCycleId": cycle_id,
                    "payrollId": payroll.id,
                    "timestamp": datetime.utcnow(),
                }, **session_args)

            if recalculated_by:
                await self.db.audit_logs.insert_one({
                    "userId": recalculated_by,
                    "entity": "Payroll",
                    "entityId": payroll.id,
                    "action": "Update",
                    "changes": [{"previousVersion": previous_version_id, "newVersion": payroll.id, "reason": reason}],
                    "timestamp": datetime.utcnow(),
                }, **session_args)
            return payroll

        async with await self.db.client.start_session() as session:
            return await session.with_transaction(persist)
