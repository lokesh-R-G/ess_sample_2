import pytest
from datetime import datetime, date
from types import SimpleNamespace

from app.services.policy_engine import PolicyEngine
from app.core.datetime_utils import IST


def _make_shift(start="10:00", end="17:30"):
    return SimpleNamespace(
        shiftCode="GEN",
        startTime=start,
        endTime=end,
        breakStartTime=None,
        breakEndTime=None,
        isCrossMidnight=False,
        version=1,
    )


def _make_policy(
    min_full=7.5,
    grace=5,
    late_threshold=15,
    late_inc_threshold=3,
    lop_half=4.0,
    lop_full=8.0,
):
    return SimpleNamespace(
        attendancePolicyCode="POL1",
        version=1,
        minHoursForFullDay=min_full,
        graceInMinutes=grace,
        lateInThresholdMinutes=late_threshold,
        lateIncrementThreshold=late_inc_threshold,
        lateHalfDayThreshold=None,
        lateFullDayThreshold=None,
        lopHalfDayHours=lop_half,
        lopFullDayHours=lop_full,
        permissionMinutes=60,
    )


def _punches(d: date, in_hm: str, out_hm: str):
    in_dt = datetime.strptime(f"{d.isoformat()} {in_hm}", "%Y-%m-%d %H:%M").replace(tzinfo=IST)
    out_dt = datetime.strptime(f"{d.isoformat()} {out_hm}", "%Y-%m-%d %H:%M").replace(tzinfo=IST)
    return [{"timestamp": in_dt}, {"timestamp": out_dt}]


def _perm(from_time, to_time, status="APPROVED"):
    return {
        "_id": f"perm-{from_time}-{to_time}",
        "approvalType": "Permission",
        "status": status,
        "requestData": {"fromTime": from_time, "toTime": to_time},
    }


def _ctx(d=date(2026, 3, 2), shift=None, policy=None, punches=None, perms=None, monthly_lates=0):
    return {
        "targetDate": d,
        "shift": shift or _make_shift(),
        "policy": policy or _make_policy(),
        "todaySchedule": {"dayType": "WORKING", "startTime": None, "endTime": None},
        "specialDay": None,
        "holidayDates": [],
        "approvedRequests": perms or [],
        "rawPunches": punches or [],
        "monthlyLateCount": monthly_lates,
    }


def test_multiple_permissions_non_overlapping_adjacent_and_both_boundaries():
    """Scenarios A, B, C, E: non-overlapping, adjacent, and both-boundary permissions."""
    # A: 10:00-11:00 + 13:00-14:00 -> 5.5h, IN 11:00, OUT 17:30
    e1 = PolicyEngine(_ctx(perms=[_perm("10:00", "11:00"), _perm("13:00", "14:00")]))
    assert e1.schedule["expectedWorkingHours"] == 5.5
    assert e1.schedule["actualStartTime"] == "11:00"
    assert e1.schedule["actualEndTime"] == "17:30"

    # C: adjacent 12:00-13:00 + 13:00-14:00 -> 5.5h
    e2 = PolicyEngine(_ctx(perms=[_perm("12:00", "13:00"), _perm("13:00", "14:00")]))
    assert e2.schedule["expectedWorkingHours"] == 5.5

    # E: both boundaries 10:00-11:00 + 16:30-17:30 -> 5.5h, IN 11:00, OUT 16:30
    e3 = PolicyEngine(_ctx(perms=[_perm("10:00", "11:00"), _perm("16:30", "17:30")]))
    assert e3.schedule["expectedWorkingHours"] == 5.5
    assert e3.schedule["actualStartTime"] == "11:00"
    assert e3.schedule["actualEndTime"] == "16:30"


def test_lop_shortfall_thresholds():
    """Q, R, S, U: LOP shortfall thresholds (Present vs Half Day vs Absent)."""
    d = date(2026, 3, 2)
    # Full day Present (7.5h worked) -> 0 LOP
    m_present = PolicyEngine(_ctx(d=d, punches=_punches(d, "10:00", "17:30"))).evaluate_attendance()
    assert m_present["status"] == "Present"
    assert m_present["lopHours"] == 0.0

    # Half Day (4.0h worked, >= 3.75h half-day threshold) -> 4.0h LOP
    m_half = PolicyEngine(_ctx(d=d, punches=_punches(d, "10:00", "14:00"))).evaluate_attendance()
    assert m_half["status"] == "Half Day"
    assert m_half["lopHours"] == 4.0

    # Absent (2.0h worked, < 3.75h) -> 8.0h LOP
    m_absent = PolicyEngine(_ctx(d=d, punches=_punches(d, "10:00", "12:00"))).evaluate_attendance()
    assert m_absent["status"] == "Absent"
    assert m_absent["lopHours"] == 8.0


def test_late_increment_threshold_and_grace():
    """Z, AA, AB, AC, AD, AE, AG: Grace period, late threshold, and lateIncrementThreshold."""
    d = date(2026, 3, 2)
    # Exact IN (10:00) -> not late
    m0 = PolicyEngine(_ctx(d=d, punches=_punches(d, "10:00", "17:30"))).evaluate_attendance()
    assert m0["lateMinutes"] == 0
    assert m0["lateIncrementApplied"] is False

    # Within lateInThresholdMinutes (10:15, 15m <= 15m) -> not late
    m15 = PolicyEngine(_ctx(d=d, punches=_punches(d, "10:15", "17:30"))).evaluate_attendance()
    assert m15["lateMinutes"] == 0
    assert m15["lateIncrementApplied"] is False

    # Beyond lateInThresholdMinutes (10:16, 16m > 15m) on 3rd late (monthly_lates=2 -> current_lates=3) -> triggers LOP
    m16 = PolicyEngine(_ctx(d=d, punches=_punches(d, "10:16", "17:46"), monthly_lates=2)).evaluate_attendance()
    assert m16["lateMinutes"] == 16
    assert m16["lateIncrementApplied"] is True
    assert m16["lateCount"] == 3
    assert m16["lopHours"] == 4.0
    assert m16["lopReason"] == "Late Increment Threshold Reached"

    # Start-time permission (10:00-11:00) with punch at 11:00 -> 0 late, 0 LOP
    m_perm = PolicyEngine(_ctx(d=d, punches=_punches(d, "11:00", "17:30"), perms=[_perm("10:00", "11:00")], monthly_lates=2)).evaluate_attendance()
    assert m_perm["lateMinutes"] == 0
    assert m_perm["lateIncrementApplied"] is False
    assert m_perm["lopHours"] == 0.0
