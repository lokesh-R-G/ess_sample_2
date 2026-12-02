import sys
import os
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock
import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.attendance_v2.services.attendance_report_builder import AttendanceReportBuilder


class _AsyncCursor:
    def __init__(self, docs):
        self._docs = list(docs)

    def __aiter__(self):
        self._iter = iter(self._docs)
        return self

    async def __anext__(self):
        try:
            return next(self._iter)
        except StopIteration:
            raise StopAsyncIteration

    async def to_list(self, length=None):
        return list(self._docs)


def _make_mock_db(collections: dict):
    db = MagicMock()
    for name, docs in collections.items():
        coll = MagicMock()
        coll.find = MagicMock(side_effect=lambda q=None, proj=None, _docs=docs: _AsyncCursor(_filter_docs(_docs, q)))
        coll.find_one = AsyncMock(side_effect=lambda q=None, sort=None, _docs=docs: next(iter(_filter_docs(_docs, q)), None))
        setattr(db, name, coll)
        db.__getitem__ = MagicMock(side_effect=lambda key, _collections=collections: getattr(db, key))
    return db


def _filter_docs(docs, query):
    if not query:
        return list(docs)
    result = []
    for d in docs:
        if _matches(d, query):
            result.append(d)
    return result


def _matches(doc, query):
    for k, v in query.items():
        if k == "$or":
            if not any(_matches(doc, sub) for sub in v):
                return False
        elif isinstance(v, dict):
            val = doc.get(k)
            if "$in" in v:
                if val not in v["$in"]:
                    return False
            if "$gte" in v:
                if val is None or val < v["$gte"]:
                    return False
            if "$lte" in v:
                if val is None or val > v["$lte"]:
                    return False
        else:
            if doc.get(k) != v:
                return False
    return True


@pytest.mark.asyncio
async def test_duplicate_employee_code_does_not_cross_join_attendance():
    employees = [
        {"employeeId": "25", "employeeCode": "202304", "firstName": "SUMATHI", "lastName": "A", "companyId": "c1"},
        {"employeeId": "37", "employeeCode": "202304", "firstName": "RAJALAKSHMI", "lastName": "N", "companyId": "c1"},
    ]
    attendance = [
        {"employeeId": "25", "employeeCode": "202304", "date": "2026-11-02", "status": "Present", "workHours": 8.5, "lopHours": 0.0},
        {"employeeId": "37", "employeeCode": "202304", "date": "2026-11-02", "status": "Absent", "workHours": 0.0, "lopHours": 8.0, "lopReason": "Missing Punches"},
    ]
    db = _make_mock_db({
        "employee_personals": [],
        "employee_employment_histories": [],
        "branchs": [],
        "departments": [],
        "designations": [],
        "companys": [],
        "attendance": attendance,
        "approvals": [],
        "leave_ledgers": [],
    })

    builder = AttendanceReportBuilder(db)
    report = await builder.build_report_data(employees, datetime(2026, 11, 1), datetime(2026, 11, 2))

    assert len(report["employees"]) == 2
    emp25 = next(e for e in report["employees"] if e["employeeId"] == "25")
    emp37 = next(e for e in report["employees"] if e["employeeId"] == "37")

    assert emp25["summary"]["present"] == 1
    assert emp25["summary"]["absent"] == 0
    assert emp25["summary"]["lopHours"] == 0.0

    assert emp37["summary"]["present"] == 0
    assert emp37["summary"]["absent"] == 1
    assert emp37["summary"]["lopHours"] == 8.0
    nov2_37 = next(r for r in emp37["rows"] if r["date"] == "2026-11-02")
    assert nov2_37["lopHours"] == 8.0
    assert nov2_37["lopReason"] == "Missing Punches"


@pytest.mark.asyncio
async def test_duplicate_canonical_employee_id_is_deduplicated():
    employees = [
        {"employeeId": "25", "employeeCode": "202103", "firstName": "SUMATHI", "lastName": "A", "companyId": "c1"},
        {"employeeId": "25", "employeeCode": "202304", "firstName": "SUMATHI", "lastName": "A", "companyId": "c1"},
    ]
    db = _make_mock_db({
        "employee_personals": [],
        "employee_employment_histories": [],
        "branchs": [],
        "departments": [],
        "designations": [],
        "companys": [],
        "attendance": [],
        "approvals": [],
        "leave_ledgers": [],
    })

    builder = AttendanceReportBuilder(db)
    report = await builder.build_report_data(employees, datetime(2026, 11, 1), datetime(2026, 11, 1))
    assert len(report["employees"]) == 1
    assert report["employees"][0]["employeeId"] == "25"


@pytest.mark.asyncio
async def test_daily_and_monthly_lop_reconciliation():
    employees = [
        {"employeeId": "13", "employeeCode": "1089", "firstName": "DEEPIKA", "lastName": "J", "companyId": "c1"},
    ]
    attendance = [
        {"employeeId": "13", "date": "2026-11-02", "status": "Half Day", "lopHours": 4.0, "lopReason": "Low Effective Hours"},
        {"employeeId": "13", "date": "2026-11-03", "status": "Absent", "lopHours": 8.0, "lopReason": "Missing Punches"},
    ]
    db = _make_mock_db({
        "employee_personals": [],
        "employee_employment_histories": [],
        "branchs": [],
        "departments": [],
        "designations": [],
        "companys": [],
        "attendance": attendance,
        "approvals": [],
        "leave_ledgers": [],
    })

    builder = AttendanceReportBuilder(db)
    report = await builder.build_report_data(employees, datetime(2026, 11, 1), datetime(2026, 11, 3))
    emp = report["employees"][0]

    assert sum(r["lopHours"] for r in emp["rows"]) == emp["summary"]["lopHours"] == 12.0
    assert sum(r["lopDays"] for r in emp["rows"]) == emp["summary"]["lopDays"] == 0.0
