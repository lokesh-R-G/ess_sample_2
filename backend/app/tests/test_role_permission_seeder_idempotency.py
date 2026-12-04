import pytest
from unittest.mock import MagicMock
from pymongo.errors import DuplicateKeyError

from app.role.engine.seed_roles import seed_roles_and_mappings, ROLE_PERMISSION_MATRIX


class FakeCursor:
    def __init__(self, docs):
        self._docs = list(docs)

    def sort(self, key, direction):
        self._docs.sort(key=lambda d: d.get(key, 0), reverse=(direction == -1))
        return self

    def limit(self, n):
        self._docs = self._docs[:n]
        return self

    async def to_list(self, length=None):
        return self._docs[:length] if length is not None else self._docs


class FakeCollection:
    def __init__(self, unique_keys=None):
        self.docs = []
        self.unique_keys = unique_keys or []
        self._id_counter = 1

    async def find_one(self, flt):
        for d in self.docs:
            if all(d.get(k) == v for k, v in flt.items()):
                return d
        return None

    def find(self, flt=None):
        flt = flt or {}
        matched = [d for d in self.docs if all(d.get(k) == v for k, v in flt.items())]
        return FakeCursor(matched)

    async def insert_one(self, doc):
        for ukeys in self.unique_keys:
            for existing in self.docs:
                if all(existing.get(k) == doc.get(k) for k in ukeys):
                    raise DuplicateKeyError(f"E11000 duplicate key error on {ukeys}")
        new_doc = dict(doc)
        new_doc.setdefault("_id", self._id_counter)
        self._id_counter += 1
        self.docs.append(new_doc)
        return MagicMock(inserted_id=new_doc["_id"])

    async def update_one(self, flt, update):
        for d in self.docs:
            if all(d.get(k) == v for k, v in flt.items()):
                if "$set" in update:
                    d.update(update["$set"])
                return MagicMock(modified_count=1)
        return MagicMock(modified_count=0)

    async def delete_many(self, flt):
        role_id = flt.get("roleId")
        nin = flt.get("permissionId", {}).get("$nin", [])
        before = len(self.docs)
        self.docs = [
            d for d in self.docs
            if not (d.get("roleId") == role_id and d.get("permissionId") not in nin)
        ]
        return MagicMock(deleted_count=before - len(self.docs))


def _make_fake_db():
    db = MagicMock()
    db.roles = FakeCollection(unique_keys=[("roleId",)])
    db.role_permissions = FakeCollection(unique_keys=[("roleId", "permissionId")])
    db.role_permission_history = FakeCollection(unique_keys=[("roleId", "permissionId", "version")])
    return db


@pytest.mark.asyncio
async def test_a_and_b_first_seed_then_idempotent_second_seed():
    """A & B: First seed creates roles/mappings/history; second seed is a no-op."""
    db = _make_fake_db()
    res1 = await seed_roles_and_mappings(db)
    assert res1["created_roles"] == 7
    assert res1["created_mappings"] > 0
    assert res1["added_history"] == res1["created_mappings"]

    hist_count_after_first = len(db.role_permission_history.docs)
    res2 = await seed_roles_and_mappings(db)
    assert res2["created_roles"] == 0
    assert res2["created_mappings"] == 0
    assert res2["added_history"] == 0
    assert len(db.role_permission_history.docs) == hist_count_after_first


@pytest.mark.asyncio
async def test_c_actual_permission_change_creates_next_version():
    """C: Actual scope change creates version 2 in history and updates mapping."""
    db = _make_fake_db()
    await seed_roles_and_mappings(db)

    # Simulate an existing mapping with different scopes
    await db.role_permissions.update_one(
        {"roleId": "manager", "permissionId": "leave.approve"},
        {"$set": {"scopes": ["SELF"]}},
    )
    res = await seed_roles_and_mappings(db)
    assert res["added_history"] == 1
    hist = [
        h for h in db.role_permission_history.docs
        if h["roleId"] == "manager" and h["permissionId"] == "leave.approve"
    ]
    assert [h["version"] for h in hist] == [1, 2]
    assert hist[1]["changeType"] == "UPDATE"
    assert hist[1]["newScopes"] == ["TEAM"]


@pytest.mark.asyncio
async def test_d_and_e_existing_v1_history_and_partial_execution_safety():
    """D & E: Existing v1 history + partial role_permissions state completes without DuplicateKeyError."""
    db = _make_fake_db()
    # Pre-seed v1 history for manager leave.approve and reimbursement.approve (as in staging)
    await db.role_permission_history.insert_one({
        "roleId": "manager",
        "permissionId": "leave.approve",
        "previousScopes": None,
        "newScopes": ["SELF", "TEAM"],
        "changeType": "ADD",
        "version": 1,
    })
    await db.role_permission_history.insert_one({
        "roleId": "manager",
        "permissionId": "reimbursement.approve",
        "previousScopes": None,
        "newScopes": ["SELF", "TEAM"],
        "changeType": "ADD",
        "version": 1,
    })
    # Partial execution: leave.approve already in role_permissions, reimbursement.approve not yet
    await db.role_permissions.insert_one({
        "roleId": "manager",
        "permissionId": "leave.approve",
        "scopes": ["TEAM"],
        "isActive": True,
        "version": 1,
    })

    res = await seed_roles_and_mappings(db)
    assert res["created_mappings"] > 0

    reimb_hist = [
        h for h in db.role_permission_history.docs
        if h["roleId"] == "manager" and h["permissionId"] == "reimbursement.approve"
    ]
    assert [h["version"] for h in reimb_hist] == [1, 2]
    assert reimb_hist[1]["newScopes"] == ["TEAM"]
