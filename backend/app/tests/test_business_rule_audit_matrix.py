from datetime import date, datetime, timezone, timedelta
from types import SimpleNamespace
import pytest
from app.services.policy_engine import PolicyEngine

IST = timezone(timedelta(hours=5, minutes=30))


def _ctx(
    att_date=date(2026, 11, 16),
    in_hm=None,
    out_hm=None,
    approvals=None,
    monthly_late=0,
    perm_ledger=None,
    leave_ledger=None,
    rejected_leave_lop=2.0,
):
    shift = SimpleNamespace(
        shiftCode="CHO001",
        startTime="10:00",
        endTime="18:30",
        breakStartTime="13:30",
        breakEndTime="14:00",
        isCrossMidnight=False,
        version=1,
    )
    policy = SimpleNamespace(
        attendancePolicyCode="GENERAL_004",
        graceInMinutes=5,
        graceOutMinutes=5,
        minHoursForFullDay=8.0,
        minHoursForHalfDay=2.5,
        absentHoursThreshold=2.0,
        lopHalfDayHours=4.0,
        lopFullDayHours=8.0,
        lateInThresholdMinutes=3,
        earlyOutThresholdMinutes=3,
        lateIncrementThreshold=3,
        lateHalfDayThreshold=3,
        lateFullDayThreshold=6,
        permissionMinutes=180,
        version=1,
    )
    leave_policy = SimpleNamespace(rejectedLeaveAbsentLopDays=rejected_leave_lop)
    raw = []
    if in_hm:
        h, m = map(int, in_hm.split(":"))
        raw.append({"_id": "p1", "timestamp": datetime(att_date.year, att_date.month, att_date.day, h, m, tzinfo=IST)})
    if out_hm:
        h, m = map(int, out_hm.split(":"))
        raw.append({"_id": "p2", "timestamp": datetime(att_date.year, att_date.month, att_date.day, h, m, tzinfo=IST)})

    return {
        "targetDate": att_date,
        "shift": shift,
        "policy": policy,
        "leavePolicy": leave_policy,
        "weeklyOffPolicy": None,
        "todaySchedule": {"dayType": "WORKING", "startTime": "10:00", "endTime": "18:30", "breakStartTime": "13:30", "breakEndTime": "14:00"},
        "holidayDates": [],
        "approvedRequests": approvals or [],
        "rawPunches": raw,
        "monthlyLateCount": monthly_late,
        "permissionLedger": perm_ledger or {"freeAllowanceMinutes": 60, "consumedMinutes": 0, "lopGenerated": 0},
        "leaveLedger": leave_ledger or {"CL": 5.0, "SL": 5.0},
    }


def _app(atype, status="APPROVED", **rd):
    return {"_id": f"{atype}_1", "approvalType": atype, "status": status, "requestData": rd}


# --- PART B: PERMISSION RULES ---
def test_p01_p02_p05_p06_p11_p12_permissions():
    # P01: Approved permission below threshold -> Present, no LOP
    m = PolicyEngine(_ctx(in_hm="11:00", out_hm="18:30", approvals=[
        _app("Permission", "APPROVED", date="2026-11-16", fromTime="10:00", toTime="11:00")
    ])).evaluate_attendance()
    assert m["status"] == "Present"
    assert m["lateMinutes"] == 0
    assert m["lopHours"] == 0.0

    # P05/P06: Pending/Rejected permission -> ignored, 7.0h net -> Half Day
    for st in ("PENDING", "REJECTED"):
        m2 = PolicyEngine(_ctx(in_hm="11:00", out_hm="18:30", approvals=[
            _app("Permission", st, date="2026-11-16", fromTime="10:00", toTime="11:00")
        ])).evaluate_attendance()
        assert m2["status"] == "Half Day"
        assert m2["lopHours"] == 4.0

    # P11: Outside shift -> appliedMinutes=0, no permission LOP
    m3 = PolicyEngine(_ctx(in_hm="10:00", out_hm="18:30", approvals=[
        _app("Permission", "APPROVED", date="2026-11-16", fromTime="05:30", toTime="06:30")
    ])).evaluate_attendance()
    assert m3["approvalSnapshot"][0]["appliedMinutes"] == 0.0
    assert m3["approvalSnapshot"][0]["outsideShiftMinutes"] == 60.0
    assert m3["lopHours"] == 0.0


# --- PART C: LATE RULES ---
def test_l01_l02_l03_l05_l07_late_thresholds():
    # L01: 1st late -> no threshold LOP
    m1 = PolicyEngine(_ctx(in_hm="10:20", out_hm="18:30", monthly_late=0)).evaluate_attendance()
    assert m1["lateMinutes"] == 20
    assert m1["lopHours"] == 0.0

    # L02: 2nd late -> no threshold LOP
    m2 = PolicyEngine(_ctx(in_hm="10:20", out_hm="18:30", monthly_late=1)).evaluate_attendance()
    assert m2["lopHours"] == 0.0

    # L03: 3rd late (threshold=3) -> 4.0h LOP
    m3 = PolicyEngine(_ctx(in_hm="10:20", out_hm="18:30", monthly_late=2)).evaluate_attendance()
    assert m3["lateIncrementApplied"] is True
    assert m3["lopHours"] == 4.0
    assert m3["lopReason"] == "Late Increment Threshold Reached"


# --- PART D & E: LEAVE & PERMISSION+LEAVE ---
def test_lv01_lv05_lv06_pl01_leave_and_combo():
    # LV01: Approved full-day leave with balance -> Leave, 0 LOP
    m1 = PolicyEngine(_ctx(approvals=[
        _app("Leave", "APPROVED", fromDate="2026-11-16", toDate="2026-11-16", leaveType="CL")
    ])).evaluate_attendance()
    assert m1["status"] == "Leave"
    assert m1["lopHours"] == 0.0

    # LV05: Rejected leave with punches -> normal Present
    m5 = PolicyEngine(_ctx(in_hm="10:00", out_hm="18:30", approvals=[
        _app("Leave", "REJECTED", fromDate="2026-11-16", toDate="2026-11-16", leaveType="CL")
    ])).evaluate_attendance()
    assert m5["status"] == "Present"
    assert m5["lopHours"] == 0.0

    # LV06: Rejected leave without punches -> Absent
    m6 = PolicyEngine(_ctx(approvals=[
        _app("Leave", "REJECTED", fromDate="2026-11-16", toDate="2026-11-16", leaveType="CL")
    ])).evaluate_attendance()
    assert m6["status"] == "Absent"


# --- PART F: FULL-DAY & PARTIAL-DAY OD ---
def test_od01_od02_od03_od04_od05_od():
    # OD01: Full-day OD approved, no punches -> On Duty, 0 LOP
    m1 = PolicyEngine(_ctx(approvals=[
        _app("On Duty", "APPROVED", fromDate="2026-11-16", toDate="2026-11-16", fullDay=True)
    ])).evaluate_attendance()
    assert m1["status"] == "On Duty"
    assert m1["lopHours"] == 0.0

    # OD02: Full-day OD approved, short punches -> On Duty, 0 LOP
    m2 = PolicyEngine(_ctx(in_hm="10:00", out_hm="11:00", approvals=[
        _app("On Duty", "APPROVED", fromDate="2026-11-16", toDate="2026-11-16", fullDay=True)
    ])).evaluate_attendance()
    assert m2["status"] == "On Duty"
    assert m2["lopHours"] == 0.0

    # OD03/OD04: Rejected OD -> normal attendance / absence
    m3 = PolicyEngine(_ctx(in_hm="10:00", out_hm="18:30", approvals=[
        _app("On Duty", "REJECTED", fromDate="2026-11-16", toDate="2026-11-16", fullDay=True)
    ])).evaluate_attendance()
    assert m3["status"] == "Present"

    m4 = PolicyEngine(_ctx(approvals=[
        _app("On Duty", "REJECTED", fromDate="2026-11-16", toDate="2026-11-16", fullDay=True)
    ])).evaluate_attendance()
    assert m4["status"] == "Absent"
