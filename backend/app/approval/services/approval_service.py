from datetime import datetime, timezone
from fastapi import HTTPException
from app.approval.repositories.approval_repository import ApprovalRepository
from app.approval.models.approval import ApprovalModel
from app.approval.schemas.approval import ApprovalSubmit, ApprovalAction
from app.attendance_v2.services.dirty_queue_service import DirtyQueueService
import uuid

class ApprovalService:
    def __init__(self, db):
        self.db = db
        self.repo = ApprovalRepository(db)

    def _utc_now(self):
        return datetime.now(timezone.utc)

    async def submit_request(self, data: ApprovalSubmit) -> ApprovalModel:
        # Resolve the actual reporting manager securely
        from bson import ObjectId
        
        emp_hist = await self.db.employee_employment_histories.find_one({
            "employeeId": data.employeeId,
            "isCurrent": True,
            "deletedAt": None
        })
        
        if not emp_hist:
            raise HTTPException(status_code=400, detail="Employee employment history not found")
            
        manager_ref = emp_hist.get("reportingManagerEmployeeId")
        if not manager_ref:
            raise HTTPException(status_code=400, detail="Reporting manager not mapped for this employee")
            
        manager_uuid = None
        
        # Check if it's an ObjectId (from V1 wizard)
        if isinstance(manager_ref, str) and len(manager_ref) == 24:
            try:
                manager_doc = await self.db.employees.find_one({"_id": ObjectId(manager_ref)})
                if manager_doc:
                    manager_uuid = manager_doc.get("employeeId")
            except Exception:
                pass
        
        # If not resolved via ObjectId, maybe it's already a UUID or we just query by employeeId
        if not manager_uuid:
            manager_doc = await self.db.employees.find_one({"employeeId": manager_ref})
            if manager_doc:
                manager_uuid = manager_doc.get("employeeId")
                
        if not manager_uuid:
            raise HTTPException(status_code=400, detail="Reporting manager identity could not be resolved")

        if data.approvalType == "Leave" and data.requestData.get("isHalfDay"):
            shift_code = emp_hist.get("shiftCode")
            if shift_code:
                shift = await self.db.shifts.find_one({"shiftCode": shift_code, "deletedAt": None, "isCurrent": True})
                if not shift:
                    shift = await self.db.shifts.find_one({"shiftCode": shift_code, "deletedAt": None})
                if shift:
                    s_start = shift.get("startTime", "09:00")
                    s_end = shift.get("endTime", "18:00")
                    b_start = shift.get("breakStartTime", "13:00")
                    b_end = shift.get("breakEndTime", "14:00")
                    
                    half_type = data.requestData.get("half")
                    if half_type == "First Half":
                        data.requestData["fromTime"] = s_start
                        data.requestData["toTime"] = b_start
                    elif half_type == "Second Half":
                        data.requestData["fromTime"] = b_end
                        data.requestData["toTime"] = s_end

        if data.approvalType == "Permission":
            rd = data.requestData
            if rd.get("fromTime") and rd.get("toTime"):
                from app.utils.time_utils import parse_to_24h
                try:
                    rd["fromTime"] = parse_to_24h(str(rd["fromTime"]))
                    rd["toTime"] = parse_to_24h(str(rd["toTime"]))
                except ValueError as ve:
                    raise HTTPException(status_code=400, detail=f"Invalid permission time format: {ve}")

                f_dt = datetime.strptime(rd["fromTime"], "%H:%M")
                t_dt = datetime.strptime(rd["toTime"], "%H:%M")
                mins = (t_dt - f_dt).total_seconds() / 60.0
                if mins <= 0:
                    raise HTTPException(status_code=400, detail="Permission end time must be after start time.")

                dt_val = rd.get("date") or rd.get("fromDate") or ""
                if len(dt_val) >= 10:
                    try:
                        from datetime import date as date_cls
                        from app.attendance_v2.services.context_resolver import AttendanceContextResolver
                        req_date = date_cls.fromisoformat(dt_val[:10])
                        resolver = AttendanceContextResolver(self.db)
                        emp_doc = await self.db.employees.find_one({"employeeId": data.employeeId, "isCurrent": True}) or await self.db.employees.find_one({"employeeId": data.employeeId})
                        emp_code = emp_doc.get("employeeCode") if emp_doc else None
                        if emp_code:
                            ctx = await resolver.resolve_context(emp_code, req_date, employee_id=data.employeeId)
                            if ctx and ctx.get("shift"):
                                from app.services.policy_engine import PolicyEngine
                                eng = PolicyEngine(ctx)
                                s_start = eng.schedule.get("startTime")
                                s_end = eng.schedule.get("endTime")
                                if s_start and s_end:
                                    s_dt = eng._get_shift_datetime(s_start)
                                    e_dt = eng._get_shift_datetime(s_end)
                                    if e_dt and s_dt and e_dt <= s_dt:
                                        e_dt += timedelta(days=1)
                                    p_s = eng._get_shift_datetime(rd["fromTime"])
                                    p_e = eng._get_shift_datetime(rd["toTime"])
                                    if s_dt and e_dt and p_s and p_e:
                                        if min(p_e, e_dt) <= max(p_s, s_dt):
                                            raise HTTPException(
                                                status_code=400,
                                                detail=f"Permission {rd['fromTime']}-{rd['toTime']} has no overlap with effective shift {s_start}-{s_end}."
                                            )
                    except HTTPException:
                        raise
                    except Exception:
                        pass

                if len(dt_val) >= 7:
                    month_str = dt_val[:7]
                    from app.attendance_v2.services.permission_ledger_service import PermissionLedgerService
                    pls = PermissionLedgerService(self.db)
                    await pls.validate_permission_limit(data.employeeId, month_str, mins)

        model = ApprovalModel(
            employeeId=data.employeeId,
            reportingManagerEmployeeId=manager_uuid,
            approvalType=data.approvalType,
            status="PENDING",
            requestData=data.requestData,
            remarks=data.remarks,
            createdAt=self._utc_now()
        )
        created_approval = await self.repo.create(model.model_dump(by_alias=True, exclude_none=True))
        
        # Dispatch Notification
        try:
            from app.notification.services.notification_service import NotificationService, NotificationType, get_approval_event_mapping
            notif_service = NotificationService(self.db)
            event_mapping = get_approval_event_mapping(data.approvalType)
            await notif_service.create_notification(
                recipient_employee_id=manager_uuid,
                notification_type=NotificationType.APPROVAL,
                event=event_mapping.get("SUBMITTED", "APPROVAL_SUBMITTED"),
                title=f"New {data.approvalType} Request",
                message=f"You have a new {data.approvalType} request from {data.employeeId}.",
                entity_type="APPROVAL_REQUEST",
                entity_id=str(created_approval.id),
                actor_employee_id=data.employeeId
            )
        except Exception as e:
            pass # Do not break transaction
            
        return created_approval
    async def execute_action(self, approval_id: str, action_data: ApprovalAction) -> ApprovalModel:
        approval = await self.repo.get_by_id(approval_id)
        if not approval:
            raise HTTPException(status_code=404, detail="Approval request not found")
            
        action = action_data.action.upper()
        if action == "APPROVE":
            if approval.approvalType == "Permission":
                rd = approval.requestData
                if rd.get("fromTime") and rd.get("toTime"):
                    try:
                        f_dt = datetime.strptime(rd["fromTime"], "%H:%M")
                        t_dt = datetime.strptime(rd["toTime"], "%H:%M")
                        mins = (t_dt - f_dt).total_seconds() / 60.0
                        if mins > 0:
                            dt_val = rd.get("date") or rd.get("fromDate") or ""
                            if len(dt_val) >= 7:
                                month_str = dt_val[:7]
                                from app.attendance_v2.services.permission_ledger_service import PermissionLedgerService
                                pls = PermissionLedgerService(self.db)
                                await pls.validate_permission_limit(approval.employeeId, month_str, mins, exclude_approval_id=approval_id)
                    except Exception as e:
                        if isinstance(e, HTTPException):
                            raise e
                        pass

            approval.status = "APPROVED"
            
            # Resolve employeeCode
            employee = await self.db.employees.find_one({"employeeId": approval.employeeId})
            if not employee or not employee.get("employeeCode"):
                raise HTTPException(status_code=400, detail="Employee or employeeCode not found")
            emp_code = employee.get("employeeCode")
            
            # Phase 7: Generate synthetic logs for Miss Punch / Mobile Punch
            if approval.approvalType in ["Miss Punch", "Mobile Punch"]:
                punch_time_str = approval.requestData.get("punchTime", self._utc_now().isoformat())
                punch_time = datetime.fromisoformat(punch_time_str.replace("Z", "+00:00"))
                
                synthetic_log = {
                    "fingerprint": f"APPROVAL_{approval_id}",
                    "empId": emp_code,
                    "timestamp": punch_time,
                    "source": "approval",
                    "deviceSn": "APPROVAL_ENGINE",
                    "approvalId": approval_id,
                    "createdAt": self._utc_now()
                }
                await self.db.attendance_logs.update_one(
                    {"fingerprint": synthetic_log["fingerprint"]},
                    {"$set": synthetic_log},
                    upsert=True
                )
                
        elif action == "REJECT":
            approval.status = "REJECTED"
        elif action == "WITHDRAW":
            approval.status = "WITHDRAWN"
        elif action == "CANCEL":
            approval.status = "CANCELLED"
        else:
            raise HTTPException(status_code=400, detail="Invalid action")
            
        approval.approvedAt = self._utc_now()
        approval.approvedBy = action_data.actedBy
        if action_data.remarks:
            approval.remarks = action_data.remarks
            
        updated = await self.repo.update(approval_id, approval.model_dump(by_alias=True, exclude={"id"}))
        
        # After update, run specialized ledger logic & dirty queueing
        if updated:
            if action == "APPROVE":
                if approval.approvalType == "Leave":
                    from app.attendance_v2.services.leave_ledger_service import LeaveLedgerService
                    ledger = LeaveLedgerService(self.db)
                    await ledger.commit_approval(approval_id)
            elif action == "CANCEL":
                if approval.approvalType == "Leave":
                    from app.attendance_v2.services.leave_ledger_service import LeaveLedgerService
                    ledger = LeaveLedgerService(self.db)
                    await ledger.rollback_approval(approval_id)
                    
            # Queue for attendance processing on APPROVE or CANCEL
            if action in ["APPROVE", "CANCEL"]:
                from app.attendance_v2.services.dirty_queue_service import DirtyQueueService
                dirty_queue = DirtyQueueService(self.db)
                
                target_from = approval.requestData.get("fromDate", approval.requestData.get("date", approval.requestData.get("punchTime", self._utc_now().isoformat())))
                target_to = approval.requestData.get("toDate", target_from)
                
                await dirty_queue.push(
                    employee_id=approval.employeeId,
                    employee_code=emp_code,
                    from_date=target_from,
                    to_date=target_to,
                    reason=f"Approval {approval.approvalType} {action}",
                    trigger="APPROVAL"
                )
                
            enriched = await self._enrich_approvals_with_employee_info([updated])
            final_approval = enriched[0]
            
            # Dispatch Notification
            try:
                from app.notification.services.notification_service import NotificationService, NotificationType, get_approval_event_mapping
                notif_service = NotificationService(self.db)
                event_mapping = get_approval_event_mapping(approval.approvalType)
                event_name = event_mapping.get(action, f"APPROVAL_{action}")
                
                await notif_service.create_notification(
                    recipient_employee_id=approval.employeeId,
                    notification_type=NotificationType.APPROVAL,
                    event=event_name,
                    title=f"{approval.approvalType} Request {action.capitalize()}d",
                    message=f"Your {approval.approvalType} request was {action.lower()}d.",
                    entity_type="APPROVAL_REQUEST",
                    entity_id=approval_id,
                    actor_employee_id=action_data.actedBy
                )
            except Exception as e:
                pass # Do not break transaction
                
            return final_approval
            
        return updated

    async def _enrich_approvals_with_employee_info(self, approvals):
        if not approvals:
            return approvals
            
        emp_ids = list(set(a.employeeId for a in approvals))
        employees_cursor = self.db.employees.find({"employeeId": {"$in": emp_ids}})
        employees = await employees_cursor.to_list(None)
        emp_map = {e.get("employeeId"): e for e in employees}
        
        personals_cursor = self.db.employee_personals.find({"employeeId": {"$in": emp_ids}, "isCurrent": True})
        personals = await personals_cursor.to_list(None)
        personal_map = {p.get("employeeId"): p for p in personals}
        
        for a in approvals:
            emp = emp_map.get(a.employeeId)
            if emp:
                a.employeeCode = emp.get("employeeCode")
            
            personal = personal_map.get(a.employeeId)
            if personal and (personal.get("firstName") or personal.get("lastName")):
                first = personal.get("firstName", "")
                last = personal.get("lastName", "")
                a.employeeName = f"{first} {last}".strip()
            elif a.employeeCode:
                a.employeeName = a.employeeCode
                
        return approvals

    async def get_manager_inbox(self, manager_employee_id: str, status: str = None, allowed_reporting_employee_ids: list = None):
        approvals = await self.repo.get_by_manager(manager_employee_id, status, allowed_reporting_employee_ids=allowed_reporting_employee_ids)
        return await self._enrich_approvals_with_employee_info(approvals)
        
    async def get_employee_requests(self, emp_id: str, status: str = None):
        approvals = await self.repo.get_by_employee(emp_id, status)
        return await self._enrich_approvals_with_employee_info(approvals)
