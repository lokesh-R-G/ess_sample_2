from datetime import datetime, timezone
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
async def test_base_repository_preserves_doj_and_rejects_empty_effective_from():
    repo = BaseRepository(_FakeDB(), "employees", _DummyModel)

    with pytest.raises(ValueError, match="effectiveFrom cannot be an empty string"):
        await repo.create({"effectiveFrom": ""})

    res = await repo.create({"dateOfJoining": "2024-03-15"})
    assert res.data["effectiveFrom"] == datetime(2024, 3, 15, 0, 0, tzinfo=timezone.utc)
