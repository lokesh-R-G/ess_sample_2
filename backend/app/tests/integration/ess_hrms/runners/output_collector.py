"""
Output Collector & Comparator: Compares original persisted attendance
with replay output from the isolated pipeline.
"""
from __future__ import annotations

from typing import Any, Optional


COMPARE_FIELDS = [
    "status",
    "inTime",
    "outTime",
    "workingHours",
    "lateMinutes",
    "lopDays",
    "shiftId",
    "policyId",
]


def compare_outputs(
    original: Optional[dict[str, Any]],
    replay: Optional[dict[str, Any]],
) -> dict[str, Any]:
    if original is None and replay is None:
        return {"comparable": False, "reason": "Neither original nor replay record exists", "diffs": {}}
    if original is None:
        return {"comparable": False, "reason": "No original persisted record for this date", "diffs": {}}
    if replay is None:
        return {"comparable": False, "reason": "Replay produced no persisted record", "diffs": {}}

    diffs: dict[str, dict[str, Any]] = {}
    for field in COMPARE_FIELDS:
        orig_val = original.get(field)
        rep_val = replay.get(field)
        if orig_val != rep_val:
            diffs[field] = {"original": orig_val, "replay": rep_val}

    return {
        "comparable": True,
        "matches": len(diffs) == 0,
        "diffs": diffs,
    }
