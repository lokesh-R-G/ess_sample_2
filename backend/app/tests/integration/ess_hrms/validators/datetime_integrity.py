"""
Date & Time Integrity Validator:
Verifies that user-entered dates, 12-hour AM/PM times, and timezones
retain their intended meaning through normalization, persistence, and API retrieval.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional
from zoneinfo import ZoneInfo


@dataclass
class DateTimeIntegrityResult:
    passed: bool
    canonical_24h: Optional[str] = None
    business_date: Optional[str] = None
    findings: list[str] = field(default_factory=list)


def normalize_user_time_12h_to_24h(time_str: str) -> str:
    """Parse 12h (e.g. '05:30 PM') or 24h ('17:30') into canonical 'HH:MM'."""
    t = time_str.strip().upper()
    if "AM" in t or "PM" in t:
        dt = datetime.strptime(t, "%I:%M %p")
        return dt.strftime("%H:%M")
    dt = datetime.strptime(t, "%H:%M")
    return dt.strftime("%H:%M")


def verify_timezone_business_date(
    iso_timestamp: str,
    expected_business_date: str,
    tz_name: str = "Asia/Kolkata",
) -> DateTimeIntegrityResult:
    dt = datetime.fromisoformat(iso_timestamp)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=ZoneInfo(tz_name))
    local_dt = dt.astimezone(ZoneInfo(tz_name))
    actual_date = local_dt.date().isoformat()
    findings: list[str] = []
    if actual_date != expected_business_date:
        findings.append(
            f"Timezone business date shift: expected={expected_business_date}, actual_local={actual_date} (tz={tz_name})"
        )
    return DateTimeIntegrityResult(
        passed=len(findings) == 0,
        canonical_24h=local_dt.strftime("%H:%M"),
        business_date=actual_date,
        findings=findings,
    )
