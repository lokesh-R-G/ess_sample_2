from datetime import datetime, timedelta

from app.core.datetime_utils import to_ist, compare_time_with_policy, IST

class PolicyEngine:
    def __init__(self, context: dict):
        self.ctx = context
        self.policy = context.get("policy")
        self.shift = context.get("shift")
        self.holiday_dates = context.get("holidayDates", [])
        self.today_schedule = context.get("todaySchedule", {"dayType": "WORKING", "startTime": None, "endTime": None})
        self.monthly_records = context.get("monthlyRecords", [])
        self.approved_requests = context.get("approvedRequests", [])
        self.raw_punches = context.get("rawPunches", [])
        self.monthly_late_count = context.get("monthlyLateCount", 0)
        self.target_date = context.get("targetDate")
        self.special_day = context.get("specialDay")
        
        # Determine canonical schedule
        self.schedule = self._calculate_expected_schedule()

    def _get_shift_datetime(self, time_str: str, day_offset: int = 0) -> datetime | None:
        if not time_str or not self.target_date:
            return None
        try:
            if time_str.count(":") == 2:
                dt = datetime.strptime(time_str, "%H:%M:%S").time()
            else:
                dt = datetime.strptime(time_str, "%H:%M").time()
            # Treat configured schedule times as local IST wall-clock time
            base_date = self.target_date + timedelta(days=day_offset)
            return datetime.combine(base_date, dt).replace(tzinfo=IST)
        except ValueError:
            return None

    def _calculate_expected_schedule(self) -> dict:
        """
        Single source of truth for the expected schedule.
        Calculates working duration based on the currently evaluated schedule (WORKING or CUTOFF).
        WEEKOFF returns None for timings.
        """
        day_type = self.today_schedule.get("dayType", "WORKING")
        
        start_str = None
        end_str = None
        source = "Shift"
        break_start = None
        break_end = None
        is_cross_midnight = False

        special_day_name = None
        special_day_type = None

        # Check for active Special Day override (Sudden Shift Change or Sudden Cutoff)
        if self.special_day and self.special_day.get("status") == "Active":
            special_day_name = self.special_day.get("eventName")
            special_day_type = self.special_day.get("dayType")

        if special_day_type == "Sudden Shift Change" and self.special_day.get("startTime") and self.special_day.get("endTime"):
            # Sudden Shift Change overrides normal shift timings completely
            start_str = self.special_day.get("startTime")
            end_str = self.special_day.get("endTime")
            source = "SpecialShift"
            day_type = "WORKING"
            is_cross_midnight = self.special_day.get("isCrossMidnight", False)
            if not is_cross_midnight and start_str and end_str and end_str < start_str:
                is_cross_midnight = True

            b_start_str = self.special_day.get("breakStartTime")
            b_end_str = self.special_day.get("breakEndTime")
            if b_start_str and b_end_str:
                break_start = self._get_shift_datetime(b_start_str)
                b_end_offset = 1 if (is_cross_midnight and b_end_str < b_start_str) else 0
                break_end = self._get_shift_datetime(b_end_str, day_offset=b_end_offset)
        elif day_type == "WEEKOFF":
            source = "WeeklyOffPolicy"
        elif day_type == "CUTOFF" and self.today_schedule.get("startTime") and self.today_schedule.get("endTime"):
            start_str = self.today_schedule.get("startTime")
            end_str = self.today_schedule.get("endTime")
            source = "WeeklyOffPolicy"
            b_s = self._get_shift_datetime(getattr(self.shift, "breakStartTime", None))
            b_e = self._get_shift_datetime(getattr(self.shift, "breakEndTime", None))
            c_s = self._get_shift_datetime(start_str)
            c_e = self._get_shift_datetime(end_str)
            if b_s and b_e and c_s and c_e:
                if b_s >= c_s and b_e <= c_e:
                    break_start = b_s
                    break_end = b_e
        else:
            # WORKING or CUTOFF fallback
            start_str = getattr(self.shift, "startTime", None)
            end_str = getattr(self.shift, "endTime", None)
            source = "Shift"
            is_cross_midnight = bool(getattr(self.shift, "isCrossMidnight", False))
            if not is_cross_midnight and start_str and end_str and end_str < start_str:
                is_cross_midnight = True

            break_start = self._get_shift_datetime(getattr(self.shift, "breakStartTime", None))
            b_end_str = getattr(self.shift, "breakEndTime", None)
            b_start_str = getattr(self.shift, "breakStartTime", None)
            b_end_offset = 1 if (is_cross_midnight and b_end_str and b_start_str and b_end_str < b_start_str) else 0
            break_end = self._get_shift_datetime(b_end_str, day_offset=b_end_offset)
            day_type = "WORKING" # Ensure fallback forces WORKING

        end_offset = 1 if (is_cross_midnight and start_str and end_str and end_str < start_str) else (1 if is_cross_midnight else 0)
        start_dt = self._get_shift_datetime(start_str)
        end_dt = self._get_shift_datetime(end_str, day_offset=end_offset)
        
        break_duration_hours = 0.0
        if break_start and break_end:
            break_duration_hours = (break_end - break_start).total_seconds() / 3600.0
                
        expected_hours = 0.0
        if start_dt and end_dt:
            expected_hours = (end_dt - start_dt).total_seconds() / 3600.0
            expected_hours = max(0.0, expected_hours - break_duration_hours)

        # Check for explicit expectedWorkingHours override (Sudden Cutoff or Sudden Shift configured expected hours)
        if self.special_day and self.special_day.get("status") == "Active":
            if special_day_type == "Sudden Cutoff" and self.special_day.get("expectedWorkingHours") is not None:
                cutoff_hours = float(self.special_day["expectedWorkingHours"])
                if cutoff_hours > 0:
                    expected_hours = cutoff_hours
                    day_type = "CUTOFF"
                    source = "SpecialDay"
            elif special_day_type == "Sudden Shift Change" and self.special_day.get("expectedWorkingHours") is not None:
                spec_hours = float(self.special_day["expectedWorkingHours"])
                if spec_hours > 0:
                    expected_hours = spec_hours

        # Resolve approved Permission intervals and adjust expectedWorkingHours / punch expectations
        actual_start_dt = start_dt
        actual_end_dt = end_dt
        actual_start_str = start_str
        actual_end_str = end_str

        if start_dt and end_dt and day_type not in ["HOLIDAY", "OFF"]:
            merged_perms, perm_hours = self._resolve_approved_permission_intervals(start_dt, end_dt)
            if perm_hours > 0:
                expected_hours = max(0.0, round(expected_hours - perm_hours, 4))
                for p_start, p_end in merged_perms:
                    if actual_start_dt and p_start <= actual_start_dt < p_end:
                        actual_start_dt = p_end
                    if actual_end_dt and p_start < actual_end_dt <= p_end:
                        actual_end_dt = p_start
                if actual_start_dt:
                    actual_start_str = actual_start_dt.strftime("%H:%M")
                if actual_end_dt:
                    actual_end_str = actual_end_dt.strftime("%H:%M")
            
        return {
            "scheduleType": day_type,
            "scheduleSource": source,
            "startTime": start_str,
            "endTime": end_str,
            "actualStartTime": actual_start_str,
            "actualEndTime": actual_end_str,
            "actualStartDt": actual_start_dt,
            "actualEndDt": actual_end_dt,
            "breakStartDt": break_start,
            "breakEndDt": break_end,
            "breakDurationHours": break_duration_hours,
            "expectedWorkingHours": expected_hours,
            "isCrossMidnight": is_cross_midnight,
            "specialDay": self.special_day,
            "specialDayName": special_day_name,
            "specialDayType": special_day_type
        }

    def _resolve_approved_permission_intervals(self, shift_start: datetime, shift_end: datetime):
        """Return merged (start, end) intervals clipped to [shift_start, shift_end] and total hours."""
        raw_intervals = []
        for req in self.approved_requests:
            if req.get("status") != "APPROVED" or req.get("approvalType") != "Permission":
                continue
            rd = req.get("requestData", {})
            f_str = rd.get("fromTime")
            t_str = rd.get("toTime")
            if not f_str or not t_str:
                continue
            p_start = self._get_shift_datetime(f_str)
            p_end = self._get_shift_datetime(t_str)
            if not p_start or not p_end or p_end <= p_start:
                continue
            clipped_start = max(p_start, shift_start)
            clipped_end = min(p_end, shift_end)
            if clipped_end > clipped_start:
                raw_intervals.append((clipped_start, clipped_end))

        if not raw_intervals:
            return [], 0.0

        raw_intervals.sort(key=lambda x: x[0])
        merged = [raw_intervals[0]]
        for cur_start, cur_end in raw_intervals[1:]:
            prev_start, prev_end = merged[-1]
            if cur_start <= prev_end:
                merged[-1] = (prev_start, max(prev_end, cur_end))
            else:
                merged.append((cur_start, cur_end))

        total_hours = sum((e - s).total_seconds() / 3600.0 for s, e in merged)
        return merged, total_hours

    def _is_holiday(self) -> bool:
        if not self.target_date:
            return False

        # 1. Sudden Holiday check from Special Day configuration
        if self.special_day and self.special_day.get("status") == "Active":
            if self.special_day.get("dayType") == "Sudden Holiday":
                return True
            
        target_str = self.target_date.strftime("%Y-%m-%d")
        for hd in self.holiday_dates:
            hd_date = hd.get("holidayDate") if isinstance(hd, dict) else getattr(hd, "holidayDate", None)
            
            if hasattr(hd_date, "strftime"):
                if hd_date.strftime("%Y-%m-%d") == target_str:
                    return True
            elif str(hd_date)[:10] == target_str:
                return True
                
        return False

    def _normalize_working_intervals(self) -> list:
        intervals = []
        if not self.raw_punches:
            return intervals
            
        # 1. Sort purely chronologically
        logs = sorted(self.raw_punches, key=lambda x: to_ist(x["timestamp"]))
        
        # 2. State machine
        current_in = None
        threshold_minutes = 5.0
        
        for log in logs:
            punch = to_ist(log["timestamp"])
            if current_in is None:
                # Check if this IN is actually a duplicate of the LAST OUT
                if intervals:
                    last_out = intervals[-1][1]
                    if last_out and (punch - last_out).total_seconds() / 60.0 <= threshold_minutes:
                        # It's a duplicate OUT. Extend the last interval's OUT to this punch.
                        intervals[-1] = (intervals[-1][0], punch)
                        continue
                current_in = punch
            else:
                diff_mins = (punch - current_in).total_seconds() / 60.0
                if diff_mins <= threshold_minutes:
                    # Duplicate IN. Ignore.
                    pass
                else:
                    # It's an OUT punch
                    intervals.append((current_in, punch))
                    current_in = None
                    
        # If there's a trailing unclosed IN
        if current_in is not None:
            intervals.append((current_in, None))
            
        return intervals

    def _normalize_approval_intervals(self) -> list:
        intervals = []
        self.approval_snapshot = []
        
        for req in self.approved_requests:
            if req.get("status") != "APPROVED":
                continue
                
            app_type = req.get("approvalType")
            if app_type in ["Permission", "On Duty", "Leave", "Miss Punch", "Mobile Punch"]:
                rd = req.get("requestData", {})
                from_time_str = rd.get("fromTime")
                to_time_str = rd.get("toTime")
                
                if app_type in ["On Duty", "Leave"] and not (from_time_str and to_time_str):
                    snapshot_item = {
                        "approvalId": str(req.get("_id", "")),
                        "approvalType": app_type,
                        "status": req.get("status"),
                        "fromDate": rd.get("fromDate", rd.get("date")),
                        "toDate": rd.get("toDate", rd.get("date")),
                        "fullDay": True,
                        "requestedMinutes": self.schedule["expectedWorkingHours"] * 60.0,
                        "appliedMinutes": self.schedule["expectedWorkingHours"] * 60.0,
                        "excessMinutes": 0.0
                    }
                    if app_type == "Leave" and rd.get("leaveType"):
                        snapshot_item["leaveType"] = rd.get("leaveType")
                    self.approval_snapshot.append(snapshot_item)
                elif from_time_str and to_time_str:
                    start = self._get_shift_datetime(from_time_str)
                    end = self._get_shift_datetime(to_time_str)
                    
                    if start and end:
                        req_mins = (end - start).total_seconds() / 60.0
                        applied_mins = req_mins
                        excess_mins = 0.0
                        
                        if app_type == "Permission":
                            s_str = self.schedule.get("startTime")
                            e_str = self.schedule.get("endTime")
                            s_dt = self._get_shift_datetime(s_str) if s_str else None
                            e_dt = self._get_shift_datetime(e_str) if e_str else None
                            if s_dt and e_dt and e_dt <= s_dt:
                                e_dt += timedelta(days=1)

                            if self.schedule.get("scheduleType") in ["HOLIDAY", "OFF"]:
                                clipped_mins = 0.0
                            elif s_dt and e_dt:
                                c_start = max(start, s_dt)
                                c_end = min(end, e_dt)
                                clipped_mins = max(0.0, (c_end - c_start).total_seconds() / 60.0)
                                start, end = c_start, c_end
                            else:
                                clipped_mins = req_mins

                            outside_shift_mins = max(0.0, req_mins - clipped_mins)
                            max_per_request = getattr(self.policy, "permissionMinutes", 60)
                            if clipped_mins > max_per_request:
                                applied_mins = float(max_per_request)
                                excess_mins = clipped_mins - max_per_request
                                end = start + timedelta(minutes=applied_mins)
                            else:
                                applied_mins = clipped_mins
                                excess_mins = 0.0
                        else:
                            outside_shift_mins = 0.0

                        if app_type in ["Permission", "On Duty", "Leave"] and applied_mins > 0:
                            intervals.append({"start": start, "end": end, "type": app_type})
                        
                        snapshot_item = {
                            "approvalId": str(req.get("_id", "")),
                            "approvalType": app_type,
                            "status": req.get("status"),
                            "fromDate": rd.get("fromDate", rd.get("date")),
                            "toDate": rd.get("toDate", rd.get("date")),
                            "fromTime": from_time_str,
                            "toTime": to_time_str,
                            "fullDay": False,
                            "requestedMinutes": req_mins,
                            "approvedMinutes": req_mins,
                            "appliedMinutes": applied_mins,
                            "outsideShiftMinutes": outside_shift_mins,
                            "excessMinutes": excess_mins
                        }
                        if app_type == "Leave" and rd.get("leaveType"):
                            snapshot_item["leaveType"] = rd.get("leaveType")
                        self.approval_snapshot.append(snapshot_item)
        return intervals

    def evaluate_attendance(self) -> dict:
        metrics = {
            "lateMinutes": 0,
            "lateCount": self.monthly_late_count,
            "earlyOutMinutes": 0,
            "effectiveHours": 0.0,
            "breakDuration": 0.0,
            "virtualBreakApplied": False,
            "lateIncrementApplied": False,
            "lopHours": 0.0,
            "lopReason": None,
            "halfDayCount": 0.0,
            "status": "Absent",
            "inTime": None,
            "outTime": None,
            
            # Phase 10.2
            "scheduleType": self.schedule["scheduleType"],
            "scheduleSource": self.schedule["scheduleSource"],
            "actualStartTime": self.schedule["actualStartTime"],
            "actualEndTime": self.schedule["actualEndTime"],
            
            # Phase 10.3 / M2.1
            "approvalSnapshot": [],

            # Special Day Configuration
            "specialDay": self.schedule.get("specialDay"),
            "specialDayName": self.schedule.get("specialDayName"),
            "specialDayType": self.schedule.get("specialDayType")
        }
        
        # Normalization of Approvals (must be called before early returns to populate snapshot)
        approval_intervals = self._normalize_approval_intervals()
        metrics["approvalSnapshot"] = self.approval_snapshot
        
        # 1. Leave / OD Override Check
        is_full_day_override = False
        override_status = None
        leave_allocation = None
        
        for req in self.approved_requests:
            if req.get("status") != "APPROVED":
                continue
                
            if req.get("approvalType") in ["Leave", "On Duty"]:
                rd = req.get("requestData", {})
                # If it has specific times, it's a partial-day approval (interval), so do not override the whole day.
                if rd.get("fromTime") and rd.get("toTime"):
                    continue
                    
                is_full_day_override = True
                override_status = req.get("approvalType")
                if override_status == "Leave":
                    leave_allocation = req.get("leaveAllocation")
                break
                
        # 2. Holiday Check
        if not is_full_day_override and self._is_holiday():
            metrics["status"] = "Holiday"
            # Normalize punches even on holidays so inTime/outTime are populated
            working_intervals = self._normalize_working_intervals()
            in_time = working_intervals[0][0] if working_intervals else None
            out_time = working_intervals[-1][1] if working_intervals else None
            metrics["inTime"] = in_time.isoformat() if in_time else None
            metrics["outTime"] = out_time.isoformat() if out_time else None
            return metrics
            
        # 3. Week Off Check
        if not is_full_day_override and self.today_schedule.get("dayType") == "WEEKOFF":
            metrics["status"] = "Week Off" if not self.raw_punches else "Week Off Worked"
            return metrics

        # 4. Absent Check
        if not self.raw_punches and not is_full_day_override:
            # Check for REJECTED leave
            rejected_leave = None
            for req in self.approved_requests:
                if req.get("approvalType") == "Leave" and req.get("status") == "REJECTED":
                    rejected_leave = req
                    break
                    
            if rejected_leave:
                metrics["status"] = "Absent"
                leave_policy = self.ctx.get("leavePolicy")
                rejected_lop = 2.0
                if leave_policy:
                    if isinstance(leave_policy, dict):
                        rejected_lop = float(leave_policy.get("rejectedLeaveAbsentLopDays", 2.0))
                    else:
                        rejected_lop = float(getattr(leave_policy, "rejectedLeaveAbsentLopDays", 2.0))
                
                # Assign LOP exactly as configured for both full and half day rejected leaves
                metrics["rejectedLeaveLopDays"] = rejected_lop
                metrics["lopReason"] = "Rejected Leave + Absent"
                metrics["rejectedLeaveApprovalId"] = str(rejected_leave.get("_id", ""))
                return metrics
            else:
                metrics["status"] = "Absent"
                metrics["lopHours"] += getattr(self.policy, "lopFullDayHours", 8.0)
                metrics["lopReason"] = "Missing Punches"
                return metrics

        working_intervals = self._normalize_working_intervals()
        
        in_time = working_intervals[0][0] if working_intervals else None
        out_time = working_intervals[-1][1] if working_intervals else None

        metrics["inTime"] = in_time.isoformat() if in_time else None
        metrics["outTime"] = out_time.isoformat() if out_time else None

        # Effective Hours
        effective_seconds = 0
        for start, end in working_intervals:
            if end:
                effective_seconds += (end - start).total_seconds()
                
        # Break Logic
        break_start = self.schedule["breakStartDt"]
        break_end = self.schedule["breakEndDt"]
        
        if break_start and break_end:
            break_seconds = (break_end - break_start).total_seconds()
            
            # Scenario A: Punched out for lunch if there are multiple intervals spanning the break
            punched_out_for_lunch = len(working_intervals) > 1
            
            if not punched_out_for_lunch and out_time and out_time > break_end and in_time < break_start:
                # Scenario B: Virtual Break Generation
                metrics["virtualBreakApplied"] = True
                metrics["breakDuration"] = self.schedule["breakDurationHours"]
                effective_seconds = max(0, effective_seconds - break_seconds)
                
            # Lunch Absence Detection
            if out_time and out_time <= break_start:
                metrics["status"] = "Half Day"
                metrics["lopHours"] += getattr(self.policy, "lopHalfDayHours", 4.0)
                metrics["lopReason"] = "Missing Second Half"
            elif in_time and in_time >= break_end:
                metrics["status"] = "Half Day"
                metrics["lopHours"] += getattr(self.policy, "lopHalfDayHours", 4.0)
                metrics["lopReason"] = "Missing First Half"
                
        metrics["effectiveHours"] = round(effective_seconds / 3600.0, 2)
        
        # Day Status (if not already Half Day due to Lunch Absence)
        if metrics["status"] not in ["Half Day"]:
            if not out_time:
                metrics["status"] = "Present (No Out)"
            else:
                expected_hours = self.schedule["expectedWorkingHours"]
                is_special_cutoff = self.schedule.get("scheduleSource") == "SpecialDay" and self.schedule.get("scheduleType") == "CUTOFF"
                is_special_shift = self.schedule.get("scheduleSource") == "SpecialShift"
                
                if is_special_cutoff:
                    # For Sudden Cutoff, the configured hours represent the full expectation for the day.
                    req_full = expected_hours
                    req_half = expected_hours / 2.0
                elif is_special_shift:
                    # For Sudden Shift Change, minHoursForFullDay/HalfDay apply against the revised shift duration
                    min_policy_full = getattr(self.policy, "minHoursForFullDay", 8.0)
                    allowable_shortage = max(0.0, 9.0 - min_policy_full)
                    req_full = max(0.0, expected_hours - allowable_shortage)
                    req_half = expected_hours / 2.0
                else:
                    # Determine the allowable shortages from the base shift to treat CUTOFF as a complete day
                    base_expected = 9.0
                    if self.shift and getattr(self.shift, "startTime", None) and getattr(self.shift, "endTime", None):
                        base_start = self._get_shift_datetime(self.shift.startTime)
                        base_end = self._get_shift_datetime(self.shift.endTime)
                        if base_start and base_end:
                            base_expected = (base_end - base_start).total_seconds() / 3600.0
                            
                    allowable_full_shortage = max(0.0, base_expected - getattr(self.policy, "minHoursForFullDay", 8.0))
                    
                    req_full = max(0.0, expected_hours - allowable_full_shortage)
                    # req_half should roughly be half of the expected hours for a complete day interpretation
                    req_half = expected_hours / 2.0
                
                if metrics["effectiveHours"] >= req_full:
                    metrics["status"] = "Present"
                elif metrics["effectiveHours"] >= req_half:
                    metrics["status"] = "Half Day"
                    metrics["lopHours"] += getattr(self.policy, "lopHalfDayHours", 4.0)
                    metrics["lopReason"] = "Low Effective Hours"
                    metrics["halfDayCount"] += 0.5
                else:
                    metrics["status"] = "Absent"
                    metrics["lopHours"] += getattr(self.policy, "lopFullDayHours", 8.0)
                    metrics["lopReason"] = "Extremely Low Effective Hours"

        # Late / Early Out evaluation
        if in_time and metrics["status"] == "Present":
            original_expected_in = self.schedule["actualStartDt"]
            adjusted_expected_in = original_expected_in
            
            # Permission Overrides
            for p in approval_intervals:
                if adjusted_expected_in and p["start"] <= adjusted_expected_in <= p["end"]:
                    adjusted_expected_in = p["end"]

            raw_late_mins = 0.0
            if original_expected_in and in_time > original_expected_in:
                raw_late_mins = (in_time - original_expected_in).total_seconds() / 60.0
                
            effective_late_mins = 0.0
            if adjusted_expected_in and in_time > adjusted_expected_in:
                effective_late_mins = (in_time - adjusted_expected_in).total_seconds() / 60.0
                
            late_occurrence = False
            if effective_late_mins > getattr(self.policy, "graceInMinutes", 0):
                if effective_late_mins > getattr(self.policy, "lateInThresholdMinutes", 15):
                    late_occurrence = True
                    
            if late_occurrence:
                metrics["lateMinutes"] = int(effective_late_mins)
                
                # Late Increment Rules
                current_lates = self.monthly_late_count + 1
                metrics["lateCount"] = current_lates
                metrics["lateIncrementApplied"] = True
                
                full_threshold = getattr(self.policy, "lateFullDayThreshold", None)
                half_threshold = getattr(self.policy, "lateHalfDayThreshold", None)
                inc_threshold = getattr(self.policy, "lateIncrementThreshold", None)
                
                # 1. Status Progression (independent of LOP)
                # Physical status remains as evaluated by effective working hours unless
                # extreme thresholds (such as full day absent threshold) explicitly require it.
                # A late arrival must NOT demote an otherwise Present employee to Half Day.
                if full_threshold and current_lates >= full_threshold:
                    metrics["status"] = "Absent"

                # 2. LOP Penalty Generation
                # Generate configured LOP hours when threshold is reached
                if inc_threshold:
                    if current_lates % inc_threshold == 0:
                        metrics["lopHours"] += getattr(self.policy, "lopHalfDayHours", 4.0)
                        metrics["lopReason"] = "Late Increment Threshold Reached"
                        metrics["halfDayCount"] += 0.5
                else:
                    # Fallback to one-time penalty if increment is disabled
                    if full_threshold and current_lates == full_threshold:
                        metrics["lopHours"] += getattr(self.policy, "lopFullDayHours", 8.0)
                        metrics["lopReason"] = "Late Full Day Threshold Reached"
                    elif half_threshold and current_lates == half_threshold:
                        metrics["lopHours"] += getattr(self.policy, "lopHalfDayHours", 4.0)
                        metrics["lopReason"] = "Late Half Day Threshold Reached"
                        metrics["halfDayCount"] += 0.5

            # Early out Logic
            # Note: For Sudden Cutoff, if effective working hours satisfy the configured expected working hours,
            # an early departure relative to the original standard shift end is expected and must not penalize the employee.
            is_special_cutoff = self.schedule.get("scheduleSource") == "SpecialDay" and self.schedule.get("scheduleType") == "CUTOFF"
            if out_time and not (is_special_cutoff and metrics["effectiveHours"] >= self.schedule["expectedWorkingHours"]):
                original_expected_out = self.schedule["actualEndDt"]
                adjusted_expected_out = original_expected_out
                
                for p in approval_intervals:
                    if adjusted_expected_out and p["start"] <= adjusted_expected_out <= p["end"]:
                        adjusted_expected_out = p["start"]

                break_start = self.schedule.get("breakStartDt")
                break_end = self.schedule.get("breakEndDt")
                if break_start and break_end and adjusted_expected_out:
                    if break_start <= adjusted_expected_out <= break_end:
                        adjusted_expected_out = break_start

                raw_early_mins = 0.0
                if original_expected_out and out_time < original_expected_out:
                    raw_early_mins = (original_expected_out - out_time).total_seconds() / 60.0
                    
                effective_early_mins = 0.0
                if adjusted_expected_out and out_time < adjusted_expected_out:
                    effective_early_mins = (adjusted_expected_out - out_time).total_seconds() / 60.0
                    
                early_occurrence = False
                if raw_early_mins > getattr(self.policy, "graceOutMinutes", 0):
                    if raw_early_mins > getattr(self.policy, "earlyOutThresholdMinutes", 15):
                        early_occurrence = True
                        
                if early_occurrence:
                    metrics["earlyOutMinutes"] = int(effective_early_mins)
                    if effective_early_mins > getattr(self.policy, "graceOutMinutes", 0):
                        if effective_early_mins > getattr(self.policy, "earlyOutThresholdMinutes", 15):
                            if metrics["status"] == "Present":
                                metrics["status"] = "Half Day"
                                metrics["lopHours"] += getattr(self.policy, "lopHalfDayHours", 4.0)
                                metrics["lopReason"] = "Early Out Beyond Threshold"
                                metrics["halfDayCount"] += 0.5
                                    
        # Force Full-Day Override Rules
        if is_full_day_override:
            metrics["status"] = override_status
            if override_status == "Leave" and leave_allocation:
                lop_val = leave_allocation.get("lop", 0.0) if isinstance(leave_allocation, dict) else (leave_allocation if isinstance(leave_allocation, (int, float)) else 0.0)
                metrics["lopHours"] = lop_val * (self.schedule["expectedWorkingHours"] or 8.0)
                metrics["lopReason"] = "Insufficient Leave Balance" if lop_val > 0 else None
                metrics["leaveLopDays"] = lop_val
            else:
                metrics["lopHours"] = 0.0
                metrics["lopReason"] = None
                
            expected = self.schedule.get("expectedWorkingHours", 0.0)
            if metrics["effectiveHours"] < expected:
                metrics["effectiveHours"] = expected
                
        metrics["approvalSnapshot"] = self.approval_snapshot
        return metrics
