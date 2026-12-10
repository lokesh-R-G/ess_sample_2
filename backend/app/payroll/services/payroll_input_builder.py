from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Optional, List, Dict, Any
from motor.motor_asyncio import AsyncIOMotorDatabase
from pydantic import BaseModel

from app.domain_models import PFRule, ESIRule, ProfessionalTaxSlab
from app.payroll.repositories.pf_rule_repository import PFRuleRepository
from app.payroll.repositories.esi_rule_repository import ESIRuleRepository
from app.salary.repositories.employee_salary_component_repository import EmployeeSalaryComponentRepository
from app.payroll.services.lop_aggregator import LopAggregator

class StatutoryDecisions(BaseModel):
    isFresher: bool = True
    isExistingPensionMember: bool = False
    wantsPf: bool = True
    wantsPension: bool = True
    pfCalculationMode: str = "Actual"
    useCeiling: bool = False
    esiEnabled: bool = True
    ptState: Optional[str] = "None"

class PayrollCalculationInput(BaseModel):
    employeeId: str
    targetDate: datetime
    workingDays: float
    lopDays: float
    statutoryDecisions: StatutoryDecisions
    components: List[Dict[str, Any]]
    pfRule: Optional[PFRule]
    esiRule: Optional[ESIRule]
    ptSlabs: List[ProfessionalTaxSlab]
    reimbursementsTotal: float = 0.0
    manualEarningsTotal: float = 0.0
    manualDeductionsTotal: float = 0.0
    # Settings Context
    salaryCalculationMethod: str = "Calendar Days"
    salaryDivisor: float = 30.0
    roundOffMethod: str = "Nearest Rupee"
    # Additional context
    reimbursementRecords: List[Dict[str, Any]] = []
    reimbursementReviewIssues: List[Dict[str, Any]] = []
    manualEarningRecords: List[Dict[str, Any]] = []
    manualDeductionRecords: List[Dict[str, Any]] = []
    leaveBalances: List[Dict[str, Any]] = []
    lopBreakdown: Dict[str, Any] = {}
    empChoice: Dict[str, Any] = {}

class PayrollInputBuilder:
    def __init__(self, db: AsyncIOMotorDatabase):
        self.db = db
        self.salary_repo = EmployeeSalaryComponentRepository(db)
        self.pf_repo = PFRuleRepository(db)
        self.esi_repo = ESIRuleRepository(db)
        from app.payroll.repositories.payroll_setting_repository import PayrollSettingRepository
        self.setting_repo = PayrollSettingRepository(db)

    async def build(
        self,
        employee_id: str,
        start_date: datetime,
        end_date: datetime,
        cycle_id: Optional[str] = None,
        company_id: Optional[str] = None,
        # Preview overrides:
        ui_statutory_decisions: Optional[StatutoryDecisions] = None,
        ui_components: Optional[List[Dict[str, Any]]] = None
    ) -> PayrollCalculationInput:
        
        # 1. Resolve Statutory Decisions
        decisions = ui_statutory_decisions
        if not decisions:
            # Phase 2: employee_statutory_profiles is the canonical source
            profile = await self.db.employee_statutory_profiles.find_one(
                {
                    "employeeId": employee_id,
                    "effectiveFrom": {"$lte": start_date},
                    "$or": [
                        {"effectiveTo": None},
                        {"effectiveTo": {"$gt": start_date}}
                    ],
                    "status": "Active"
                },
                sort=[("version", -1)]
            )
            
            if profile:
                decisions = StatutoryDecisions(
                    isFresher=profile.get("isFresher", True),
                    isExistingPensionMember=profile.get("isExistingPensionMember", False),
                    wantsPf=profile.get("wantsPf", True),
                    wantsPension=profile.get("wantsPension", True),
                    pfCalculationMode=profile.get("pfCalculationMode", "Actual"),
                    useCeiling=profile.get("useCeiling", False),
                    esiEnabled=profile.get("esiEnabled", True),
                    ptState=profile.get("ptState", "None")
                )
            else:
                # Fallback to legacy for unmigrated
                emp_personal = await self.db.employee_personals.find_one({"employeeId": employee_id}) or {}
                legacy = emp_personal.get("statutoryChoice", {})
                config = await self.db.employee_payroll_configs.find_one({"employeeId": employee_id}) or {}
                
                decisions = StatutoryDecisions(
                    isFresher=legacy.get("isFresher", True),
                    isExistingPensionMember=legacy.get("isExistingPensionMember", False),
                    wantsPf=legacy.get("wantsPf", config.get("wantsPf", True)),
                    wantsPension=legacy.get("wantsPension", True),
                    pfCalculationMode=legacy.get("pfCalculationMode", "Actual"),
                    useCeiling=legacy.get("useCeiling", False),
                    esiEnabled=legacy.get("esiEnabled", config.get("esiEnabled", True)),
                    ptState=legacy.get("ptState", config.get("ptState", "None"))
                )
                
        emp_choice = {
            "wantsPf": decisions.wantsPf,
            "wantsPension": decisions.wantsPension,
            "isFresher": decisions.isFresher,
            "useCeiling": decisions.useCeiling or decisions.pfCalculationMode == "Ceiling",
            "isExistingPensionMember": decisions.isExistingPensionMember
        }

        # 2. Resolve Rules
        pf_rule = await self.pf_repo.resolve_policy_by_date(start_date)
        esi_rule = await self.esi_repo.resolve_policy_by_date(start_date)

        policy_query = {
            "state": decisions.ptState,
            "effectiveFrom": {"$lte": start_date},
            "$or": [
                {"effectiveTo": None},
                {"effectiveTo": {"$gt": start_date}},
                {"effectiveUntil": None},
                {"effectiveUntil": {"$gt": start_date}}
            ]
        }
        pt_slabs_cursor = self.db.pt_slabs.find(policy_query)
        pt_slabs = [ProfessionalTaxSlab(**d) for d in await pt_slabs_cursor.to_list(length=None)]

        # 3. Resolve Components
        components = ui_components
        if components is None:
            components = await self.salary_repo.get_components_by_employee_and_date(employee_id, start_date)

        # 4. Resolve Attendance / LOP
        lop_result_obj = None
        lop_days = 0.0
        
        # Determine actual calendar days in period
        calendar_days = (end_date - start_date).days + 1
        
        # Still determine attendance working days for LOP aggregation
        working_days = calendar_days
        
        if ui_components is None:
            attendance_cursor = self.db.attendance.find({
                "employeeId": employee_id,
                "date": {"$gte": start_date.strftime("%Y-%m-%d"), "$lte": end_date.strftime("%Y-%m-%d")}
            })
            attendance_records = [doc async for doc in attendance_cursor]
            lop_result_obj = LopAggregator.aggregate_lop(attendance_records)
            lop_days = lop_result_obj.totalLopDays
            working_days = lop_result_obj.workingDays
        else:
            if working_days <= 1:
                working_days = 30
                calendar_days = 30

        # 4.5 Resolve Salary Divisor from Payroll Settings
        payroll_settings = await self.setting_repo.get_active_setting(start_date)
        calc_method = payroll_settings.defaultSalaryCalculationMethod if payroll_settings else "Calendar Days"
        round_off_method = payroll_settings.roundOffMethod if payroll_settings else "Nearest Rupee"
        
        salary_divisor = float(calendar_days)
        if calc_method == "Fixed 30 Days":
            salary_divisor = 30.0
        elif calc_method == "Calendar Days":
            salary_divisor = float(calendar_days)
        elif calc_method == "Working Days" or calc_method == "Attendance Based":
            # Preserve existing behavior for these explicit settings: fallback to attendance length
            salary_divisor = float(working_days)

        # 5. Resolve Manual Additions/Deductions
        reimbursements = []
        reimbursement_review_issues = []
        manual_earnings = []
        manual_deductions = []
        if ui_components is None:
            reimbursements_cursor = self.db.reimbursement_claims.find({
                "employeeId": employee_id,
                "status": {"$in": ["PAYROLL_ELIGIBLE", "PAYROLL_INCLUDED"]},
                "deletedAt": None
            })
            raw_reimb = [doc async for doc in reimbursements_cursor]
            for rr in raw_reimb:
                claim_id = rr.get("claimId") or rr.get("id")
                revision = rr.get("revision", 0)
                issue = None
                if not cycle_id:
                    issue = "PAYROLL_CYCLE_REQUIRED"
                elif rr.get("payrollCycleId") != cycle_id:
                    issue = "UNASSIGNED_OR_DIFFERENT_PAYROLL_CYCLE"
                elif not company_id:
                    issue = "PAYROLL_COMPANY_CONTEXT_REQUIRED"
                elif (rr.get("companyIdAtExpense") or rr.get("companyId")) != company_id:
                    issue = "HISTORICAL_COMPANY_MISMATCH"
                elif rr.get("managerApprovedRevision") != revision or rr.get("accountsApprovedRevision") != revision:
                    issue = "APPROVAL_REVISION_MISMATCH"
                elif rr.get("status") == "PAYROLL_ELIGIBLE" and rr.get("payrollInclusionActive") is True:
                    issue = "INCLUSION_STATE_CONFLICT"
                elif rr.get("status") == "PAYROLL_INCLUDED" and rr.get("payrollInclusionActive") is False:
                    issue = "INCLUSION_ALREADY_INVALIDATED"
                try:
                    approved_amount = Decimal(str(rr.get("approvedAmount")))
                except (InvalidOperation, ValueError):
                    approved_amount = None
                if issue is None and (approved_amount is None or not approved_amount.is_finite() or approved_amount <= 0):
                    issue = "MISSING_INVALID_OR_ZERO_APPROVED_AMOUNT"
                if issue:
                    reimbursement_review_issues.append({"claimId": claim_id, "reason": issue})
                    continue
                rr["approvedAmount"] = float(approved_amount)
                reimbursements.append(rr)
            
            # Fetch all active manual SalaryComponents
            manual_components_cursor = self.db.salary_components.find({
                "inputMode": "MANUAL",
                "isActive": True,
                "deletedAt": None
            })
            manual_components = {str(c["_id"]): c async for c in manual_components_cursor}

            deductions_query = {
                "employeeId": employee_id,
                "status": "Active",
                "deletedAt": None
            }
            if cycle_id:
                deductions_query["payrollCycleId"] = cycle_id
            else:
                deductions_query["payrollPeriod"] = start_date.strftime("%Y-%m")
            raw_manual = [doc async for doc in self.db.manual_payroll_adjustments.find(deductions_query)]
            
            # Group adjustments by componentId or fallback to legacy deductionType mapping
            adj_by_comp = {}
            for rm in raw_manual:
                if "componentId" in rm and rm["componentId"]:
                    adj_by_comp[rm["componentId"]] = rm
                elif "deductionType" in rm:
                    adj_by_comp[rm["deductionType"]] = rm # legacy fallback

            # Create full records for all manual components (defaults to 0)
            for comp_id, comp in manual_components.items():
                adj = adj_by_comp.get(comp_id)
                if not adj and "name" in comp:
                    adj = adj_by_comp.get(comp["name"]) # legacy match by name
                
                amount = float(adj.get("amount", 0.0)) if adj else 0.0
                
                record = {
                    "componentId": comp_id,
                    "componentCode": comp.get("code"),
                    "componentName": comp.get("name"),
                    "deductionType": comp.get("name"), # Ensure backward compat with payslip builder
                    "componentType": comp.get("componentType"),
                    "inputMode": "MANUAL",
                    "amount": amount,
                    "pfApplicable": comp.get("pfApplicable", False),
                    "esiApplicable": comp.get("esiApplicable", False),
                    "ptApplicable": comp.get("ptApplicable", False),
                    "includeInGross": comp.get("includeInGross", True)
                }
                
                if comp.get("componentType") == "Earning":
                    manual_earnings.append(record)
                else:
                    manual_deductions.append(record)
            
            # Also include any legacy deductions that didn't match a component (to not lose data)
            for rm in raw_manual:
                if rm.get("componentId") not in manual_components and rm.get("deductionType") and rm.get("deductionType") not in [c.get("name") for c in manual_components.values()]:
                    rm["_id"] = str(rm["_id"])
                    rm["componentName"] = rm["deductionType"]
                    manual_deductions.append(rm)
            
        # 6. Resolve Leave Balances (for snapshotting only, not for LOP)
        leave_balances = []
        if ui_components is None:
            # We fetch active leave balances for the year in which the payroll period falls
            # (Assuming the leave ledger year corresponds to targetDate.year)
            leave_query = {
                "employeeId": employee_id,
                "calendarYear": start_date.year
            }
            raw_balances = [doc async for doc in self.db.leave_ledgers.find(leave_query)]
            for rb in raw_balances:
                rb["_id"] = str(rb["_id"])
                leave_balances.append(rb)

        return PayrollCalculationInput(
            employeeId=employee_id,
            targetDate=start_date,
            workingDays=working_days,
            lopDays=lop_days,
            statutoryDecisions=decisions,
            components=components if components else [],
            pfRule=pf_rule,
            esiRule=esi_rule,
            ptSlabs=pt_slabs,
            reimbursementsTotal=float(sum((Decimal(str(r["approvedAmount"])) for r in reimbursements), Decimal("0"))),
            manualEarningsTotal=sum(e.get("amount", 0.0) for e in manual_earnings),
            manualDeductionsTotal=sum(d.get("amount", 0.0) for d in manual_deductions),
            reimbursementRecords=reimbursements,
            reimbursementReviewIssues=reimbursement_review_issues,
            manualEarningRecords=manual_earnings,
            manualDeductionRecords=manual_deductions,
            leaveBalances=leave_balances,
            lopBreakdown=lop_result_obj.model_dump() if lop_result_obj else {},
            empChoice=emp_choice,
            salaryCalculationMethod=calc_method,
            salaryDivisor=salary_divisor,
            roundOffMethod=round_off_method
        )
