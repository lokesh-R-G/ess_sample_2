import uuid
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation

from motor.motor_asyncio import AsyncIOMotorDatabase

from app.reimbursement.repositories.claim_identity import (
    resolve_claim_by_id,
)
from app.reimbursement.schemas import TripSheetRequest
from app.reimbursement_policy.models.trip_allowance_policy import TripAllowancePolicyModel
from app.payroll.services.payroll_run_service import PayrollRunService


class ReimbursementService:
    def __init__(self, db: AsyncIOMotorDatabase, transaction_runner=None):
        self.db = db
        # Explicit injection is reserved for isolated unit tests. Production
        # uses MongoDB sessions and fails closed if transactions are unavailable.
        self._transaction_runner = transaction_runner

    async def get_active_trip_allowance(self, company_id: str, date_str: str) -> TripAllowancePolicyModel:
        cursor = self.db.trip_allowance_policies.find({
            "companyId": company_id,
            "policyCode": "TRIP_ALL_DEFAULT",
            "effectiveFrom": {"$lte": date_str},
            "$or": [{"effectiveTo": None}, {"effectiveTo": {"$gt": date_str}}],
        }).sort("version", -1)
        docs = await cursor.to_list(length=1)
        if not docs:
            raise ValueError("No active Trip Allowance Policy found for the company on this date.")
        docs[0]["_id"] = str(docs[0]["_id"])
        return TripAllowancePolicyModel(**docs[0])

    async def create_trip_sheet_claim(self, employee_id: str, company_id: str, branch_id: str, req: TripSheetRequest) -> dict:
        if not employee_id:
            raise ValueError("A permanent employee identity is required.")
        expense_history = await self._resolve_expense_history(employee_id, req.tripDate)
        if not expense_history.get("companyId"):
            raise ValueError("Employment history does not identify a company for the expense date.")
        company_id = expense_history["companyId"]
        branch_id = expense_history.get("branchId")
        policy = await self.get_active_trip_allowance(company_id, req.tripDate)
        if req.tripType not in policy.allowedTripTypes:
            raise ValueError(f"Trip type {req.tripType} is not allowed under current policy.")

        calculated_distance = req.endOdometer - req.startOdometer
        if calculated_distance <= 0:
            raise ValueError("End odometer must be strictly greater than start odometer.")

        calculated_amount = calculated_distance * policy.ratePerKm
        claim_id = str(uuid.uuid4())
        now = datetime.now(timezone.utc)
        trip_doc = {
            "claimId": claim_id,
            "tripDate": req.tripDate,
            "fromLocation": req.fromLocation,
            "toLocation": req.toLocation,
            "tripType": req.tripType,
            "startOdometer": req.startOdometer,
            "endOdometer": req.endOdometer,
            "claimedDistance": req.claimedDistance,
            "calculatedDistance": calculated_distance,
            "ratePerKm": policy.ratePerKm,
            "calculatedAmount": calculated_amount,
            "policyCode": policy.policyCode,
            "policyVersion": policy.version,
        }
        reimbursement_doc = {
            "id": claim_id,
            "claimId": claim_id,
            "employeeId": employee_id,
            "companyId": company_id,
            "branchId": branch_id,
            "companyIdAtExpense": company_id,
            "branchIdAtExpense": branch_id,
            "expenseDate": req.tripDate,
            "claimType": "TRIP_SHEET",
            "description": req.description,
            "status": "SUBMITTED",
            "payrollEligible": False,
            "revision": 0,
            "originalInputs": {
                "tripDate": req.tripDate,
                "tripType": req.tripType,
                "startOdometer": req.startOdometer,
                "endOdometer": req.endOdometer,
                "claimedDistance": req.claimedDistance,
            },
            "originalCalculation": {
                "calculatedDistance": calculated_distance,
                "ratePerKm": policy.ratePerKm,
                "calculatedAmount": calculated_amount,
                "policyCode": policy.policyCode,
                "policyVersion": policy.version,
            },
            # This is an explicit submission-time calculation proposal. Final
            # approvedAmount is written only by the Accounts final action.
            "proposedAmount": calculated_amount,
            "calculatedAmount": calculated_amount,
            "approvedAmount": None,
            "managerApprovedRevision": None,
            "accountsApprovedRevision": None,
            "hodStatus": None,
            "accountsStatus": None,
            "createdAt": now,
            "tripSheet": trip_doc,
            "attachments": [],
        }
        await self.db.reimbursement_claims.insert_one(reimbursement_doc)
        return {"claimId": claim_id, "status": "SUBMITTED", "calculatedAmount": calculated_amount}

    async def _resolve_expense_history(self, employee_id: str, expense_date: str) -> dict:
        try:
            when = date.fromisoformat(expense_date[:10])
        except (TypeError, ValueError):
            raise ValueError("Expense date must be a valid ISO date.")
        histories = await self.db.employee_employment_histories.find({
            "employeeId": employee_id,
            "deletedAt": None,
        }).to_list(length=500)

        def as_date(value):
            if isinstance(value, datetime):
                return value.date()
            if isinstance(value, date):
                return value
            if isinstance(value, str):
                try:
                    return date.fromisoformat(value[:10])
                except ValueError:
                    return None
            return None

        intervals = []
        for history in histories:
            start = as_date(history.get("effectiveFrom"))
            if start is None:
                continue
            end = as_date(history.get("effectiveTo"))
            intervals.append((start, end, history))
        matches = []
        for start, explicit_end, history in intervals:
            later_starts = [item[0] for item in intervals if item[0] > start]
            inferred_end = min(later_starts) if later_starts else None
            end = explicit_end or inferred_end
            if start <= when and (end is None or when < end):
                matches.append(history)
        if len(matches) != 1:
            raise ValueError("Employment history for the expense date is missing or ambiguous; manual review is required.")
        return matches[0]

    async def resolve_claim(self, claim_id: str, session=None) -> dict:
        return await resolve_claim_by_id(self.db, claim_id, session=session)

    async def get_my_claims(self, employee_id: str) -> list:
        cursor = self.db.reimbursement_claims.find({"employeeId": employee_id})
        return await self.format_claims(cursor)

    async def get_hod_pending_claims(self, company_id: str, hod_employee_id: str) -> list:
        if not company_id or not hod_employee_id:
            return []
        team_histories = await self.db.employee_employment_histories.find(
            {"managerId": hod_employee_id, "isCurrent": True, "deletedAt": None},
            {"employeeId": 1},
        ).to_list(length=500)
        team_emp_ids = list({h["employeeId"] for h in team_histories if h.get("employeeId") and h["employeeId"] != hod_employee_id})
        if not team_emp_ids:
            return []
        cursor = self.db.reimbursement_claims.find({
            "companyId": company_id,
            "employeeId": {"$in": team_emp_ids},
            "status": {"$in": ["SUBMITTED", "PENDING_MANAGER_REVIEW"]},
        })
        return await self.format_claims(cursor)

    async def _perform_transaction(self, operation):
        """Run a workflow transition atomically; unsupported sessions fail closed."""
        if self._transaction_runner is not None:
            return await self._transaction_runner(operation)
        async with await self.db.client.start_session() as session:
            return await session.with_transaction(operation)

    @staticmethod
    def _session_options(session):
        return {"session": session} if session is not None else {}

    @staticmethod
    def calculate_trip_amount(distance_km: float, policy: TripAllowancePolicyModel) -> float:
        if distance_km <= 0:
            raise ValueError("Distance must be greater than zero.")
        return distance_km * policy.ratePerKm

    @staticmethod
    def _revision_filter(claim: dict, expected_revision: int | None) -> dict:
        revision = claim.get("revision", 0)
        if expected_revision is None and revision != 0:
            raise ValueError("Expected revision is required for a revised reimbursement claim.")
        if expected_revision is not None and expected_revision != revision:
            raise ValueError("Stale reimbursement revision; refresh and retry.")
        result = {"_id": claim["_id"], "status": claim.get("status")}
        if "revision" in claim:
            result["revision"] = revision
        else:
            result["revision"] = {"$exists": False}
        return result

    @staticmethod
    def _validate_action(action: str) -> None:
        if action not in {"APPROVE", "REJECT"}:
            raise ValueError("Action must be APPROVE or REJECT.")

    async def process_hod_action(
        self, claim_id: str, hod_id: str, action: str, reason: str = None,
        expected_revision: int | None = None, request_id: str | None = None,
    ) -> dict:
        self._validate_action(action)

        async def transition(session):
            claim = await self.resolve_claim(claim_id, session=session)
            previous_status = claim.get("status")
            if previous_status not in ("SUBMITTED", "PENDING_MANAGER_REVIEW"):
                raise ValueError(f"Invalid state transition from {previous_status} for Manager action.")
            employee_id = claim.get("employeeId")
            if not employee_id or employee_id == hod_id:
                raise ValueError("Unauthorized: managers cannot approve their own reimbursement.")

            emp_hist = await self.db.employee_employment_histories.find_one({
                "employeeId": employee_id,
                "isCurrent": True,
                "deletedAt": None,
            }, **self._session_options(session))
            if not emp_hist or emp_hist.get("managerId") != hod_id:
                raise ValueError("Unauthorized: you are not the current reporting manager for this employee.")

            revision = claim.get("revision", 0)
            new_status = "HOD_APPROVED" if action == "APPROVE" else "HOD_REJECTED"
            now = datetime.now(timezone.utc)
            update = {
                "hodStatus": action,
                "status": new_status,
                "hodRejectionReason": reason if action == "REJECT" else None,
                "payrollEligible": False,
                "updatedAt": now,
            }
            if action == "APPROVE":
                update["managerApprovedRevision"] = revision
                update["managerApprovedAt"] = now
                update["managerApprovedBy"] = hod_id
            result = await self.db.reimbursement_claims.update_one(
                self._revision_filter(claim, expected_revision), {"$set": update}, **self._session_options(session),
            )
            if result.matched_count != 1:
                raise ValueError("Stale reimbursement state; refresh and retry.")
            await self.db.reimbursement_audit_logs.insert_one({
                "claimId": claim.get("claimId") or claim.get("id"),
                "employeeId": employee_id,
                "companyId": claim.get("companyIdAtExpense") or claim.get("companyId"),
                "actorId": hod_id,
                "actorRole": "Manager",
                "action": "MANAGER_APPROVED" if action == "APPROVE" else "MANAGER_REJECTED",
                "previousStatus": previous_status,
                "newStatus": new_status,
                "revision": revision,
                "reason": reason,
                "requestId": request_id,
                "timestamp": now,
            }, **self._session_options(session))
            return {"status": "Success", "claimId": claim.get("claimId") or claim.get("id"), "newStatus": new_status, "revision": revision}

        return await self._perform_transaction(transition)

    async def get_accounts_pending_claims(self, company_id: str) -> list:
        if not company_id:
            return []
        cursor = self.db.reimbursement_claims.find({
            "companyId": company_id,
            "status": "HOD_APPROVED",
        })
        return await self.format_claims(cursor)

    async def modify_claim(
        self, claim_id: str, accounts_id: str, distance_km: float | None,
        amount_override: float | None, reason: str, expected_revision: int | None = None,
        request_id: str | None = None,
    ) -> dict:
        reason = (reason or "").strip()
        if not reason:
            raise ValueError("Modification reason is mandatory.")
        if distance_km is None and amount_override is None:
            raise ValueError("At least one financial input or explicit amount override is required.")

        async def transition(session):
            claim = await self.resolve_claim(claim_id, session=session)
            previous_status = claim.get("status")
            if previous_status not in {"HOD_APPROVED", "PAYROLL_ELIGIBLE", "PAYROLL_INCLUDED"}:
                raise ValueError(f"Invalid state transition from {previous_status} for Accounts modification.")
            revision = claim.get("revision", 0)
            if expected_revision is not None and revision != expected_revision:
                raise ValueError("Stale reimbursement revision; refresh and retry.")

            now = datetime.now(timezone.utc)
            included_cycle_id = claim.get("payrollCycleId") if previous_status == "PAYROLL_INCLUDED" else None
            liability_company_id = claim.get("companyIdAtExpense") or claim.get("companyId")
            if included_cycle_id:
                await PayrollRunService(self.db).flag_reimbursement_recalculation_required(
                    included_cycle_id, liability_company_id, claim.get("claimId") or claim.get("id"), session=session,
                )
            set_fields = {
                "status": "PENDING_MANAGER_REVIEW",
                "payrollEligible": False,
                "revision": revision + 1,
                "updatedAt": now,
                "returnedByAccounts": True,
                "accountsApprovedRevision": None,
                "approvedAmount": None,
            }
            unset_fields = {}
            if included_cycle_id:
                set_fields["previousPayrollInclusion"] = {
                    "cycleId": included_cycle_id,
                    "revision": revision,
                    "amount": claim.get("approvedAmount"),
                    "invalidatedAt": now,
                }
                set_fields["payrollInclusionActive"] = False
                unset_fields["payrollCycleId"] = ""
            original_values = {}
            modified_values = {}

            if distance_km is not None:
                if claim.get("claimType") != "TRIP_SHEET":
                    raise ValueError("Distance changes are supported only for trip-sheet reimbursements.")
                expense_date = claim.get("expenseDate") or claim.get("tripSheet", {}).get("tripDate")
                liability_company = claim.get("companyIdAtExpense") or claim.get("companyId")
                if not expense_date or not liability_company:
                    raise ValueError("Expense date or historical liability company is missing.")
                policy = await self.get_active_trip_allowance(liability_company, expense_date)
                revised_amount = self.calculate_trip_amount(distance_km, policy)
                original_values["distanceKm"] = claim.get("revisedInputs", {}).get("distanceKm", claim.get("tripSheet", {}).get("calculatedDistance"))
                modified_values["distanceKm"] = distance_km
                revised_inputs = dict(claim.get("revisedInputs") or claim.get("originalInputs") or {})
                revised_inputs["distanceKm"] = distance_km
                revised_calc = {
                    "distanceKm": distance_km,
                    "ratePerKm": policy.ratePerKm,
                    "calculatedAmount": revised_amount,
                    "policyCode": policy.policyCode,
                    "policyVersion": policy.version,
                }
                set_fields["revisedInputs"] = revised_inputs
                set_fields["revisedCalculation"] = revised_calc
                set_fields["proposedAmount"] = revised_amount
                # A new calculation revision invalidates any older override.
                if claim.get("proposedOverride"):
                    set_fields["previousOverrideProposal"] = claim["proposedOverride"]
                unset_fields["proposedOverride"] = ""
                set_fields["distanceKm"] = distance_km
                set_fields["amount"] = revised_amount
                original_values["calculatedAmount"] = claim.get("revisedCalculation", {}).get("calculatedAmount", claim.get("calculatedAmount"))
                modified_values["calculatedAmount"] = revised_amount
            else:
                revised_amount = claim.get("revisedCalculation", {}).get("calculatedAmount")
                if revised_amount is None:
                    revised_amount = claim.get("proposedAmount")

            if amount_override is not None:
                if amount_override < 0:
                    raise ValueError("Override amount cannot be negative.")
                original_values["proposedAmount"] = claim.get("proposedOverride", {}).get("amount") if isinstance(claim.get("proposedOverride"), dict) else claim.get("proposedAmount")
                modified_values["overrideAmount"] = amount_override
                set_fields["proposedOverride"] = {
                    "amount": amount_override,
                    "reason": reason,
                    "actorId": accounts_id,
                    "proposedAt": now,
                    "revision": revision + 1,
                }
                set_fields["proposedAmount"] = amount_override
                set_fields["amount"] = amount_override

            update = {"$set": set_fields}
            if unset_fields:
                update["$unset"] = unset_fields
            if claim.get("proposedOverride"):
                update["$push"] = {"overrideProposalHistory": claim["proposedOverride"]}
                set_fields.pop("previousOverrideProposal", None)
            result = await self.db.reimbursement_claims.update_one(
                self._revision_filter(claim, expected_revision), update, **self._session_options(session),
            )
            if result.matched_count != 1:
                raise ValueError("Stale reimbursement state; refresh and retry.")
            await self.db.reimbursement_audit_logs.insert_one({
                "claimId": claim.get("claimId") or claim.get("id"),
                "employeeId": claim.get("employeeId"),
                "companyId": claim.get("companyIdAtExpense") or claim.get("companyId"),
                "actorId": accounts_id,
                "actorRole": "Accounts",
                "action": "ACCOUNTS_MODIFIED",
                "previousStatus": previous_status,
                "newStatus": "PENDING_MANAGER_REVIEW",
                "previousRevision": revision,
                "newRevision": revision + 1,
                "payrollCycleId": included_cycle_id,
                "originalValues": original_values,
                "modifiedValues": modified_values,
                "modificationReason": reason,
                "requestId": request_id,
                "timestamp": now,
            }, **self._session_options(session))
            return {
                "message": "Reimbursement modified and returned to reporting manager for review",
                "claimId": claim.get("claimId") or claim.get("id"),
                "previousStatus": previous_status,
                "newStatus": "PENDING_MANAGER_REVIEW",
                "revision": revision + 1,
            }

        return await self._perform_transaction(transition)

    async def process_accounts_action(
        self, claim_id: str, accounts_id: str, action: str, reason: str = None,
        expected_revision: int | None = None, request_id: str | None = None,
    ) -> dict:
        self._validate_action(action)

        async def transition(session):
            claim = await self.resolve_claim(claim_id, session=session)
            previous_status = claim.get("status")
            if previous_status != "HOD_APPROVED":
                raise ValueError(f"Invalid state transition from {previous_status} for Accounts action.")

            revision = claim.get("revision", 0)
            if action == "APPROVE":
                if claim.get("managerApprovedRevision") != revision:
                    raise ValueError("Manager approval does not match the current financial revision.")
                candidate = claim.get("proposedOverride", {}).get("amount") if isinstance(claim.get("proposedOverride"), dict) else claim.get("proposedAmount")
                if candidate is None:
                    raise ValueError("A valid explicit approved amount is required; claim was not changed.")
                try:
                    amount = Decimal(str(candidate))
                except (InvalidOperation, ValueError):
                    raise ValueError("The proposed approved amount is invalid.")
                if not amount.is_finite() or amount < 0:
                    raise ValueError("The proposed approved amount is invalid.")
                # D-16 is pending. Fail closed for zero rather than establishing
                # a financial policy by assumption.
                if amount == 0:
                    raise ValueError("Zero-value final approval is pending Finance policy confirmation.")
            else:
                amount = None

            now = datetime.now(timezone.utc)
            new_status = "PAYROLL_ELIGIBLE" if action == "APPROVE" else "REJECTED"
            update = {
                "accountsStatus": action,
                "status": new_status,
                "payrollEligible": action == "APPROVE",
                "accountsRejectionReason": reason if action == "REJECT" else None,
                "updatedAt": now,
            }
            if action == "APPROVE":
                update.update({
                    "approvedAmount": float(amount),
                    "accountsApprovedRevision": revision,
                    "accountsApprovedAt": now,
                    "accountsApprovedBy": accounts_id,
                })
            result = await self.db.reimbursement_claims.update_one(
                self._revision_filter(claim, expected_revision), {"$set": update}, **self._session_options(session),
            )
            if result.matched_count != 1:
                raise ValueError("Stale reimbursement state; refresh and retry.")
            await self.db.reimbursement_audit_logs.insert_one({
                "claimId": claim.get("claimId") or claim.get("id"),
                "employeeId": claim.get("employeeId"),
                "companyId": claim.get("companyIdAtExpense") or claim.get("companyId"),
                "actorId": accounts_id,
                "actorRole": "Accounts",
                "action": "ACCOUNTS_FINAL_APPROVED" if action == "APPROVE" else "ACCOUNTS_REJECTED",
                "previousStatus": previous_status,
                "newStatus": new_status,
                "previousAmount": claim.get("approvedAmount"),
                "newAmount": float(amount) if amount is not None else None,
                "revision": revision,
                "reason": reason,
                "requestId": request_id,
                "timestamp": now,
            }, **self._session_options(session))
            return {"status": "Success", "claimId": claim.get("claimId") or claim.get("id"), "newStatus": new_status, "revision": revision}

        return await self._perform_transaction(transition)

    async def format_claims(self, cursor) -> list:
        docs = await cursor.to_list(length=100)
        for doc in docs:
            doc.pop("_id", None)
        return docs
