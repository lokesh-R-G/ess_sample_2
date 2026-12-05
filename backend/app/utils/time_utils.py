import re
from datetime import datetime


def parse_to_24h(time_str: str) -> str:
    """
    Parse a 12-hour (with AM/PM) or 24-hour time string into canonical 'HH:MM' 24-hour format.
    Raises ValueError on invalid input. Never infers AM/PM from locale or current time.
    """
    if not isinstance(time_str, str) or not time_str.strip():
        raise ValueError("Time string must be a non-empty string")
    s = time_str.strip().upper()

    # 12-hour format with AM/PM
    m12 = re.fullmatch(r"(\d{1,2}):(\d{2})(?::(\d{2}))?\s*(AM|PM)", s)
    if m12:
        hh = int(m12.group(1))
        mm = int(m12.group(2))
        ampm = m12.group(4)
        if hh < 1 or hh > 12 or mm < 0 or mm > 59:
            raise ValueError(f"Invalid 12-hour time: {time_str}")
        if ampm == "AM":
            hh = 0 if hh == 12 else hh
        else:
            hh = 12 if hh == 12 else hh + 12
        return f"{hh:02d}:{mm:02d}"

    # 24-hour format
    m24 = re.fullmatch(r"(\d{1,2}):(\d{2})(?::(\d{2}))?", s)
    if m24:
        hh = int(m24.group(1))
        mm = int(m24.group(2))
        if hh < 0 or hh > 23 or mm < 0 or mm > 59:
            raise ValueError(f"Invalid 24-hour time: {time_str}")
        return f"{hh:02d}:{mm:02d}"

    raise ValueError(f"Unrecognized time format: {time_str}")


def format_to_12h(time_24h: str) -> str:
    """Format canonical 'HH:MM' (or 'HH:MM:SS') 24-hour string into 'hh:mm AM/PM'."""
    canonical = parse_to_24h(time_24h)
    dt = datetime.strptime(canonical, "%H:%M")
    return dt.strftime("%I:%M %p")
