"""
Dedicated Date & Time Integrity Test Suite.
"""
from __future__ import annotations

import pytest
from app.tests.integration.ess_hrms.validators.datetime_integrity import (
    normalize_user_time_12h_to_24h,
    verify_timezone_business_date,
)


@pytest.mark.parametrize(
    "raw_time,expected_24h",
    [
        ("05:30 AM", "05:30"),
        ("05:30 PM", "17:30"),
        ("12:00 AM", "00:00"),
        ("12:00 PM", "12:00"),
        ("11:59 PM", "23:59"),
    ],
)
def test_12h_to_24h_time_preservation(raw_time: str, expected_24h: str) -> None:
    assert normalize_user_time_12h_to_24h(raw_time) == expected_24h


def test_timezone_business_date_preservation_ist() -> None:
    # 00:30 IST on 2026-11-06 is 19:00 UTC on 2026-11-05; business date must remain 2026-11-06
    res = verify_timezone_business_date(
        iso_timestamp="2026-11-05T19:00:00+00:00",
        expected_business_date="2026-11-06",
        tz_name="Asia/Kolkata",
    )
    assert res.passed, res.findings
    assert res.business_date == "2026-11-06"
    assert res.canonical_24h == "00:30"
