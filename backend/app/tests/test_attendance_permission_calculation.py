import pytest
from datetime import datetime, date
from types import SimpleNamespace

from app.services.policy_engine import PolicyEngine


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


def _make_policy(min_full=7.5):
    return SimpleNamespace(
        attendancePolicyCode="POL1",
        version=1,
        minHoursForFullDay=min_full,
        graceInMinutes=0,
        lateInThresholdMinutes=15,
        lopHalfDayHours=4.0,
        lopFullDayHours=8.0,
        permissionMinutes=60,
        lateHalfDayThreshold=None,
    )


def _make_ctx(
    target_date=date(2026, 3, 2),
    shift=None,
    policy=None,
    day_type="WORKING",
    cutoff_start=None,
    cutoff_end=None,
    special_day=None,
    approved_requests=None,
    raw_punches=None,
):
    return {
        "targetDate": target_date,
        "shift": shift or _make_shift(),
        "policy": policy or _make_policy(),
        "todaySchedule": {"dayType": day_type, "startTime": cutoff_start, "endTime": cutoff_end},
        "specialDay": special_day,
        "holidayDates": [],
        "approvedRequests": approved_requests or [],
        "rawPunches": raw_punches or [],
        "monthlyLateCount": 0,
    }


def _perm(from_time, to_time, status="APPROVED"):
    return {
        "_id": f"perm-{from_time}-{to_time}",
        "approvalType": "Permission",
        "status": status,
        "requestData": {"fromTime": from_time, "toTime": to_time},
    }


def _punches(d: date, in_hm: str, out_hm: str):
    from app.core.datetime_utils import IST
    in_dt = datetime.strptime(f"{d.isoformat()} {in_hm}", "%Y-%m-%d %H:%M").replace(tzinfo=IST)
    out_dt = datetime.strptime(f"{d.isoformat()} {out_hm}", "%Y-%m-%d %H:%M").replace(tzinfo=IST)
    return [{"timestamp": in_dt}, {"timestamp": out_dt}]


def test_a_full_day_permission_at_shift_start():
    """A: 7.5h shift (10:00-17:30) + 1h permission (10:00-11:00) -> 6.5h expected, IN 11:00, Present, no LOP."""
    d = date(2026, 3, 2)
    ctx = _make_ctx(
        target_date=d,
        approved_requests=[_perm("10:00", "11:00", "APPROVED")],
        raw_punches=_punches(d, "11:00", "17:30"),
    )
    engine = PolicyEngine(ctx)
    assert engine.schedule["expectedWorkingHours"] == 6.5
    assert engine.schedule["actualStartTime"] == "11:00"
    assert engine.schedule["actualEndTime"] == "17:30"
    metrics = engine.evaluate_attendance()
    assert metrics["status"] == "Present"
    assert metrics["lopHours"] == 0.0
    assert metrics["lateMinutes"] == 0


def test_b_full_day_permission_at_shift_end():
    """B: 7.5h shift (10:00-17:30) + 1h permission (16:30-17:30) -> 6.5h expected, OUT 16:30."""
    ctx = _make_ctx(approved_requests=[_perm("16:30", "17:30", "APPROVED")])
    engine = PolicyEngine(ctx)
    assert engine.schedule["expectedWorkingHours"] == 6.5
    assert engine.schedule["actualStartTime"] == "10:00"
    assert engine.schedule["actualEndTime"] == "16:30"


def test_c_full_day_permission_in_middle():
    """C: 7.5h shift (10:00-17:30) + 1h permission (13:00-14:00) -> 6.5h expected, IN/OUT unchanged."""
    ctx = _make_ctx(approved_requests=[_perm("13:00", "14:00", "APPROVED")])
    engine = PolicyEngine(ctx)
    assert engine.schedule["expectedWorkingHours"] == 6.5
    assert engine.schedule["actualStartTime"] == "10:00"
    assert engine.schedule["actualEndTime"] == "17:30"


def test_d_and_n_half_day_expected_hours_with_permission():
    """D & N: 4h expected hours (e.g. Sudden Cutoff 4h) + 1h permission -> 3h expected."""
    ctx = _make_ctx(
        special_day={
            "status": "Active",
            "dayType": "Sudden Cutoff",
            "startTime": "10:00",
            "endTime": "14:00",
            "expectedWorkingHours": 4.0,
        },
        approved_requests=[_perm("10:00", "11:00", "APPROVED")],
    )
    engine = PolicyEngine(ctx)
    assert engine.schedule["expectedWorkingHours"] == 3.0


def test_e_f_g_pending_rejected_cancelled_permissions_ignored():
    """E, F, G: Pending, Rejected, Cancelled permissions do not adjust expected hours."""
    for st in ["PENDING", "REJECTED", "CANCELLED"]:
        ctx = _make_ctx(approved_requests=[_perm("10:00", "11:00", st)])
        engine = PolicyEngine(ctx)
        assert engine.schedule["expectedWorkingHours"] == 7.5
        assert engine.schedule["actualStartTime"] == "10:00"


def test_h_multiple_overlapping_permissions_no_double_count():
    """H: Overlapping approved permissions (10:00-11:00 and 10:30-11:30) -> 1.5h total, not 2h."""
    ctx = _make_ctx(approved_requests=[_perm("10:00", "11:00"), _perm("10:30", "11:30")])
    engine = PolicyEngine(ctx)
    assert engine.schedule["expectedWorkingHours"] == 6.0


def test_i_permission_outside_shift_no_deduction():
    """I: Permission outside shift (08:00-09:00 for 10:00-17:30 shift) -> 0 deduction."""
    ctx = _make_ctx(approved_requests=[_perm("08:00", "09:00", "APPROVED")])
    engine = PolicyEngine(ctx)
    assert engine.schedule["expectedWorkingHours"] == 7.5


def test_j_k_l_m_shift_hierarchy_with_permission():
    """J, K, L, M: Regular, Cutoff, Sudden Shift Change, Sudden Cutoff all apply permission after shift resolution."""
    # J: Regular
    assert PolicyEngine(_make_ctx(approved_requests=[_perm("10:00", "11:00")])).schedule["expectedWorkingHours"] == 6.5
    # K: Cutoff
    ctx_k = _make_ctx(day_type="CUTOFF", cutoff_start="10:00", cutoff_end="14:00", approved_requests=[_perm("10:00", "11:00")])
    assert PolicyEngine(ctx_k).schedule["expectedWorkingHours"] == 3.0
    # L: Sudden Shift Change
    ctx_l = _make_ctx(
        special_day={"status": "Active", "dayType": "Sudden Shift Change", "startTime": "09:00", "endTime": "17:00"},
        approved_requests=[_perm("09:00", "10:00")],
    )
    assert PolicyEngine(ctx_l).schedule["expectedWorkingHours"] == 7.0
    # M: Sudden Cutoff
    ctx_m = _make_ctx(
        special_day={"status": "Active", "dayType": "Sudden Cutoff", "startTime": "10:00", "endTime": "15:00", "expectedWorkingHours": 5.0},
        approved_requests=[_perm("10:00", "11:00")],
    )
    assert PolicyEngine(ctx_m).schedule["expectedWorkingHours"] == 4.0


def test_p_q_r_idempotent_recalculation_and_cancellation():
    """P, Q, R: Repeated recalculation is idempotent; approval -> 6.5h; cancellation -> 7.5h restored."""
    ctx = _make_ctx(approved_requests=[_perm("10:00", "11:00", "APPROVED")])
    assert PolicyEngine(ctx).schedule["expectedWorkingHours"] == 6.5
    assert PolicyEngine(ctx).schedule["expectedWorkingHours"] == 6.5  # idempotent

    # Cancelled
    ctx_cancelled = _make_ctx(approved_requests=[_perm("10:00", "11:00", "CANCELLED")])
    assert PolicyEngine(ctx_cancelled).schedule["expectedWorkingHours"] == 7.5
