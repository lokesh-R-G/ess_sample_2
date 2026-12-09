from datetime import datetime, timezone
from zoneinfo import ZoneInfo
import pytest
from app.employee.repositories.base_repository import BaseRepository


class _DummyModel:
    def __init__(self, **kwargs):
        self.data = kwargs


class _FakeInsertResult:
    inserted_id = "507f1f77bcf86cd799439011"


class _FakeCollection:
    name = "employees"

    async def insert_one(self, doc, session=None):
        return _FakeInsertResult()


class _FakeDB:
    def __getitem__(self, name):
        return _FakeCollection()


@pytest.mark.asyncio
async def test_base_repository_rejects_missing_or_empty_effective_from():
    repo = BaseRepository(_FakeDB(), "employees", _DummyModel)

    with pytest.raises(ValueError, match="effectiveFrom cannot be an empty string"):
        await repo.create({"effectiveFrom": ""})

    with pytest.raises(ValueError, match="effectiveFrom or dateOfJoining is required"):
        await repo.create({"firstName": "Test"})

    res = await repo.create({"dateOfJoining": "2024-03-15"})
    assert res.data["effectiveFrom"] == datetime(2024, 3, 15, 0, 0, tzinfo=timezone.utc)


def test_ist_to_utc_midnight_boundary_preservation():
    ist = ZoneInfo("Asia/Kolkata")
    # 2026-03-15 00:30 IST is 2026-03-14 19:00 UTC; business date in IST must remain 2026-03-15
    ist_dt = datetime(2026, 3, 15, 0, 30, tzinfo=ist)
    utc_dt = ist_dt.astimezone(timezone.utc)
    assert utc_dt.date().isoformat() == "2026-03-14"
    assert utc_dt.astimezone(ist).date().isoformat() == "2026-03-15"
