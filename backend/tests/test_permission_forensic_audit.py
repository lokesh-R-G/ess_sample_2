from datetime import date, datetime, timezone, timedelta
from types import SimpleNamespace
import pytest
from app.services.policy_engine import PolicyEngine
from app.utils.time_utils import parse_to_24h, format_to_12h

IST = timezone(timedelta(hours=5, minutes=30))


def _make_ctx(att_date=date(2026, 11, 16), in_dt=None, out_dt=None, approvals=None, day_type="WORKING"):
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
    raw_punches = []
    if in_dt:
        raw_punches.append({"_id": "p1", "timestamp": in_dt})
    if out_dt:
        raw_punches.append({"_id": "p2", "timestamp": out_dt})

    return {
        "date": att_date,
        "shift": shift,
        "policy": policy,
        "weeklyOffPolicy": None,
        "todaySchedule": {"dayType": day_type, "startTime": None, "endTime": None},
        "holidayDates": [],
        "approvals": approvals or [],
        "rawPunches": raw_punches,
        "monthlyLateCount": 0,
        "permissionLedger": {"freeAllowanceMinutes": 60, "consumedMinutes": 0, "lopGenerated": 0},
    }


def _perm(date_str, from_time, to_time, status="APPROVED"):
    return {
        "_id": "perm1",
        "approvalType": "Permission",
        "status": status,
        "requestData": {"date": date_str, "fromTime": from_time, "toTime": to_time},
    }


@pytest.mark.parametrize("inp,expected", [
    ("05:30 AM", "05:30"),
    ("06:30 AM", "06:30"),
    ("05:30 PM", "17:30"),
    ("06:30 PM", "18:30"),
    ("12:00 AM", "00:00"),
    ("12:00 PM", "12:00"),
    ("12:30 PM", "12:30"),
    ("12:30 AM", "00:30"),
])
def test_ampm_canonical_conversion(inp, expected):
    assert parse_to_24h(inp) == expected
    assert format_to_12h(expected) == inp


def test_emp_1089_scenario_a_outside_shift_0530_am():
    d = date(2026, 11, 6)
    ctx = _make_ctx(
        att_date=d,
        in_dt=datetime(2026, 11, 6, 10, 1, 3, tzinfo=IST),
        out_dt=datetime(2026, 11, 6, 17, 31, 23, tzinfo=IST),
        approvals=[_perm("2026-11-06", "05:30", "06:30", "APPROVED")],
    )
    engine = PolicyEngine(ctx)
    m = engine.evaluate_attendance()
    assert engine.schedule["expectedWorkingHours"] == 8.0
    assert m["status"] == "Half Day"
    assert m["lopHours"] == 4.0
    snap = m["approvalSnapshot"][0]
    assert snap["appliedMinutes"] == 0.0
    assert snap["outsideShiftMinutes"] == 60.0


def test_emp_1089_scenario_b_valid_shift_end_0530_pm():
    d = date(2026, 11, 6)
    f_24 = parse_to_24h("05:30 PM")
    t_24 = parse_to_24h("06:30 PM")
    ctx = _make_ctx(
        att_date=d,
        in_dt=datetime(2026, 11, 6, 10, 1, 3, tzinfo=IST),
        out_dt=datetime(2026, 11, 6, 17, 31, 23, tzinfo=IST),
        approvals=[_perm("2026-11-06", f_24, t_24, "APPROVED")],
    )
    engine = PolicyEngine(ctx)
    m = engine.evaluate_attendance()
    assert engine.schedule["expectedWorkingHours"] == 7.0
    assert m["status"] == "Present"
    assert m["lopHours"] == 0.0
    snap = m["approvalSnapshot"][0]
    assert snap["appliedMinutes"] == 60.0
    assert snap["outsideShiftMinutes"] == 0.0


def test_approved_permission_at_shift_start_no_late():
    d = date(2026, 11, 16)
    ctx = _make_ctx(
        att_date=d,
        in_dt=datetime(2026, 11, 16, 11, 0, tzinfo=IST),
        out_dt=datetime(2026, 11, 16, 18, 30, tzinfo=IST),
        approvals=[_perm("2026-11-16", "10:00", "11:00", "APPROVED")],
    )
    m = PolicyEngine(ctx).evaluate_attendance()
    assert m["status"] == "Present"
    assert m["lateMinutes"] == 0
    assert m["lateIncrementApplied"] is False
    assert m["lopHours"] == 0.0
