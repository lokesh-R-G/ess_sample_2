import pytest
from datetime import datetime
from unittest.mock import MagicMock, AsyncMock
from bson import ObjectId

from app.employee.repositories.employee_repository import EmployeeRepository
from app.payroll.routes.payroll_run_routes import get_cycle_attendance_ledger


class AsyncCursorMock:
    def __init__(self, docs):
        self._docs = docs

    async def to_list(self, length=None):
        if length is not None:
            return self._docs[:length]
        return self._docs


def _matches_expr(doc, expr, vars_map=None):
    vars_map = vars_map or {}
    if "$and" in expr:
        return all(_matches_expr(doc, sub, vars_map) for sub in expr["$and"])
    if "$eq" in expr:
        a, b = expr["$eq"]
        va = vars_map[a[2:]] if isinstance(a, str) and a.startswith("$$") else (doc.get(a[1:]) if isinstance(a, str) and a.startswith("$") else a)
        vb = vars_map[b[2:]] if isinstance(b, str) and b.startswith("$$") else (doc.get(b[1:]) if isinstance(b, str) and b.startswith("$") else b)
        return va == vb
    if "$lte" in expr:
        a, b = expr["$lte"]
        va = vars_map[a[2:]] if isinstance(a, str) and a.startswith("$$") else (doc.get(a[1:]) if isinstance(a, str) and a.startswith("$") else a)
        vb = vars_map[b[2:]] if isinstance(b, str) and b.startswith("$$") else (doc.get(b[1:]) if isinstance(b, str) and b.startswith("$") else b)
        return va is not None and vb is not None and va <= vb
    return True


def _matches_filter(doc, flt, vars_map=None):
    for k, v in flt.items():
        if k == "$expr":
            if not _matches_expr(doc, v, vars_map):
                return False
        elif k == "$or":
            if not any(_matches_filter(doc, sub, vars_map) for sub in v):
                return False
        elif isinstance(v, dict):
            val = _get_nested(doc, k)
            if "$gt" in v:
                if val is None or not (val > v["$gt"]):
                    return False
            elif "$in" in v:
                if val not in v["$in"]:
                    return False
            elif "$gte" in v or "$lte" in v:
                if "$gte" in v and (val is None or val < v["$gte"]):
                    return False
                if "$lte" in v and (val is None or val > v["$lte"]):
                    return False
        else:
            if _get_nested(doc, k) != v:
                return False
    return True


def _get_nested(doc, key):
    cur = doc
    for part in key.split("."):
        if isinstance(cur, dict):
            cur = cur.get(part)
        else:
            return None
    return cur


class InMemoryCollection:
    def __init__(self, docs=None):
        self.docs = list(docs or [])

    async def find_one(self, flt=None):
        flt = flt or {}
        for d in self.docs:
            if _matches_filter(d, flt):
                return d
        return None

    def find(self, flt=None):
        flt = flt or {}
        matched = [d for d in self.docs if _matches_filter(d, flt)]
        return AsyncCursorMock(matched)

    def aggregate(self, pipeline, db_collections=None):
        db_collections = db_collections or {}
        rows = [dict(d) for d in self.docs]
        for stage in pipeline:
            if "$match" in stage:
                rows = [r for r in rows if _matches_filter(r, stage["$match"])]
            elif "$lookup" in stage:
                lk = stage["$lookup"]
                target_col = db_collections[lk["from"]]
                let_vars = lk.get("let", {})
                sub_pipe = lk["pipeline"]
                as_field = lk["as"]
                for r in rows:
                    vars_map = {vk: r.get(vv[1:]) for vk, vv in let_vars.items()}
                    sub_rows = [dict(td) for td in target_col.docs]
                    for sp in sub_pipe:
                        if "$match" in sp:
                            sub_rows = [sr for sr in sub_rows if _matches_filter(sr, sp["$match"], vars_map)]
                        elif "$sort" in sp:
                            for sk, sdir in sp["$sort"].items():
                                sub_rows.sort(key=lambda x: x.get(sk) or datetime.min, reverse=(sdir == -1))
                        elif "$limit" in sp:
                            sub_rows = sub_rows[:sp["$limit"]]
                    r[as_field] = sub_rows
            elif "$unwind" in stage:
                uw = stage["$unwind"]
                path = uw["path"].lstrip("$")
                preserve = uw.get("preserveNullAndEmptyArrays", False)
                new_rows = []
                for r in rows:
                    vals = r.get(path) or []
                    if vals:
                        for val in vals:
                            nr = dict(r)
                            nr[path] = val
                            new_rows.append(nr)
                    elif preserve:
                        nr = dict(r)
                        nr[path] = None
                        new_rows.append(nr)
                rows = new_rows
            elif "$project" in stage:
                proj = stage["$project"]
                new_rows = []
                for r in rows:
                    nr = {}
                    for pk, pv in proj.items():
                        if pk == "_id" and pv == 0:
                            continue
                        if pv == 1:
                            nr[pk] = r.get(pk)
                        elif isinstance(pv, str) and pv.startswith("$"):
                            nr[pk] = _get_nested(r, pv[1:])
                        elif isinstance(pv, dict) and "$toString" in pv:
                            nr[pk] = str(_get_nested(r, pv["$toString"][1:]))
                    new_rows.append(nr)
                rows = new_rows
        return AsyncCursorMock(rows)


def _make_mock_db(employees_docs, employment_docs, personal_docs=None, attendance_docs=None, cycle_doc=None):
    emp_col = InMemoryCollection(employees_docs)
    eh_col = InMemoryCollection(employment_docs)
    pers_col = InMemoryCollection(personal_docs or [])
    att_col = InMemoryCollection(attendance_docs or [])
    branch_col = InMemoryCollection([])
    cycle_col = InMemoryCollection([cycle_doc] if cycle_doc else [])

    collections = {
        "employees": emp_col,
        "employee_employment_histories": eh_col,
        "employee_personals": pers_col,
        "attendance": att_col,
        "branches": branch_col,
        "payroll_cycles": cycle_col,
    }

    # Patch aggregate to pass collections map
    orig_agg = emp_col.aggregate
    emp_col.aggregate = lambda pipeline: orig_agg(pipeline, collections)

    db = MagicMock()
    db.__getitem__.side_effect = lambda name: collections[name]
    db.employees = emp_col
    db.employee_employment_histories = eh_col
    db.employee_personals = pers_col
    db.attendance = att_col
    db.branches = branch_col
    db.payroll_cycles = cycle_col
    return db


@pytest.mark.asyncio
async def test_a_historical_and_current_records():
    """Test A: One employeeId with isCurrent=false and isCurrent=true returns only current."""
    db = _make_mock_db(
        employees_docs=[
            {"employeeId": "UUID-123", "employeeCode": "1021", "isCurrent": False, "status": "Active", "deletedAt": None},
            {"employeeId": "UUID-123", "employeeCode": "1021", "isCurrent": True, "status": "Active", "deletedAt": None},
        ],
        employment_docs=[
            {"employeeId": "UUID-123", "companyId": "COMP-1", "branchId": "BR-1", "isCurrent": True, "deletedAt": None}
        ],
    )
    repo = EmployeeRepository(db)
    res = await repo.get_company_employees(company_id="COMP-1")
    assert len(res) == 1
    assert res[0]["employeeId"] == "UUID-123"


@pytest.mark.asyncio
async def test_b_multiple_historical_records():
    """Test B: One employeeId with multiple historical records and one current returns exactly one."""
    db = _make_mock_db(
        employees_docs=[
            {"employeeId": "UUID-123", "employeeCode": "1021", "isCurrent": False, "status": "Active", "deletedAt": None},
            {"employeeId": "UUID-123", "employeeCode": "1021", "isCurrent": False, "status": "Active", "deletedAt": None},
            {"employeeId": "UUID-123", "employeeCode": "1021", "isCurrent": False, "status": "Active", "deletedAt": None},
            {"employeeId": "UUID-123", "employeeCode": "1021", "isCurrent": True, "status": "Active", "deletedAt": None},
        ],
        employment_docs=[
            {"employeeId": "UUID-123", "companyId": "COMP-1", "branchId": "BR-1", "isCurrent": True, "deletedAt": None}
        ],
    )
    repo = EmployeeRepository(db)
    res = await repo.get_company_employees(company_id="COMP-1")
    assert len(res) == 1


@pytest.mark.asyncio
async def test_c_multiple_employees():
    """Test C: Multiple employeeIds each with historical and current return one per employeeId."""
    db = _make_mock_db(
        employees_docs=[
            {"employeeId": "UUID-1", "employeeCode": "101", "isCurrent": False, "status": "Active", "deletedAt": None},
            {"employeeId": "UUID-1", "employeeCode": "101", "isCurrent": True, "status": "Active", "deletedAt": None},
            {"employeeId": "UUID-2", "employeeCode": "102", "isCurrent": False, "status": "Active", "deletedAt": None},
            {"employeeId": "UUID-2", "employeeCode": "102", "isCurrent": True, "status": "Active", "deletedAt": None},
        ],
        employment_docs=[
            {"employeeId": "UUID-1", "companyId": "COMP-1", "branchId": "BR-1", "isCurrent": True, "deletedAt": None},
            {"employeeId": "UUID-2", "companyId": "COMP-1", "branchId": "BR-1", "isCurrent": True, "deletedAt": None},
        ],
    )
    repo = EmployeeRepository(db)
    res = await repo.get_company_employees(company_id="COMP-1")
    assert len(res) == 2
    assert {r["employeeId"] for r in res} == {"UUID-1", "UUID-2"}


@pytest.mark.asyncio
async def test_d_no_current_record():
    """Test D: EmployeeId with only historical records is not silently selected as current."""
    db = _make_mock_db(
        employees_docs=[
            {"employeeId": "UUID-999", "employeeCode": "999", "isCurrent": False, "status": "Active", "deletedAt": None},
        ],
        employment_docs=[
            {"employeeId": "UUID-999", "companyId": "COMP-1", "branchId": "BR-1", "isCurrent": True, "deletedAt": None},
        ],
    )
    repo = EmployeeRepository(db)
    res = await repo.get_company_employees(company_id="COMP-1")
    assert res == []


@pytest.mark.asyncio
async def test_e_multiple_current_records_integrity_detection():
    """Test E: Detect integrity violation when multiple isCurrent=true documents exist for one employeeId."""
    db = _make_mock_db(
        employees_docs=[
            {"employeeId": "UUID-DUP", "employeeCode": "500", "isCurrent": True, "status": "Active", "deletedAt": None},
            {"employeeId": "UUID-DUP", "employeeCode": "500", "isCurrent": True, "status": "Active", "deletedAt": None},
        ],
        employment_docs=[],
    )
    current_docs = await db.employees.find({"employeeId": "UUID-DUP", "isCurrent": True}).to_list(length=None)
    assert len(current_docs) > 1, "Integrity violation: multiple isCurrent=True docs must be detectable"


@pytest.mark.asyncio
async def test_f_company_isolation():
    """Test F: Filtering current records preserves company-level isolation."""
    db = _make_mock_db(
        employees_docs=[
            {"employeeId": "UUID-A", "employeeCode": "101", "isCurrent": True, "status": "Active", "deletedAt": None},
            {"employeeId": "UUID-B", "employeeCode": "102", "isCurrent": True, "status": "Active", "deletedAt": None},
        ],
        employment_docs=[
            {"employeeId": "UUID-A", "companyId": "COMP-1", "branchId": "BR-1", "isCurrent": True, "deletedAt": None},
            {"employeeId": "UUID-B", "companyId": "COMP-2", "branchId": "BR-2", "isCurrent": True, "deletedAt": None},
        ],
    )
    repo = EmployeeRepository(db)
    res = await repo.get_company_employees(company_id="COMP-1")
    assert len(res) == 1
    assert res[0]["employeeId"] == "UUID-A"


@pytest.mark.asyncio
async def test_g_payroll_attendance_ledger_no_historical_duplicates():
    """Test G: Payroll attendance-ledger endpoint returns one row per employeeId without historical duplicates."""
    cycle_oid = ObjectId("6ae9bdda5cdb6a654e549f6b")
    db = _make_mock_db(
        employees_docs=[
            {"employeeId": "UUID-123", "employeeCode": "1021", "isCurrent": False, "status": "Active", "deletedAt": None},
            {"employeeId": "UUID-123", "employeeCode": "1021", "isCurrent": True, "status": "Active", "deletedAt": None},
        ],
        employment_docs=[
            {
                "employeeId": "UUID-123",
                "companyId": "6ad1ce72dfca17dd33bf53c2",
                "branchId": "BR-1",
                "effectiveFrom": datetime(2026, 1, 1),
                "isCurrent": True,
                "deletedAt": None,
            }
        ],
        personal_docs=[
            {"employeeId": "UUID-123", "firstName": "Alice", "lastName": "Smith", "isCurrent": True}
        ],
        attendance_docs=[
            {"employeeId": "UUID-123", "date": "2026-03-01", "status": "Present"}
        ],
        cycle_doc={
            "_id": cycle_oid,
            "startDate": datetime(2026, 3, 1),
            "endDate": datetime(2026, 3, 31),
        },
    )

    rows = await get_cycle_attendance_ledger(
        cycle_id=str(cycle_oid),
        companyId="6ad1ce72dfca17dd33bf53c2",
        branchId=None,
        db=db,
        current_user={"role": "admin"},
        _admin=True,
    )
    assert len(rows) == 1
    assert rows[0]["employeeId"] == "UUID-123"
    assert rows[0]["presentDays"] == 1.0
