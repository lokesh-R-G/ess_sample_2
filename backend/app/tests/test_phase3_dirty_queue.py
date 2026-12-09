from datetime import datetime, timedelta, timezone
import pytest
from app.attendance_v2.services.dirty_queue_service import DirtyQueueService


class _FakeUpdateResult:
    def __init__(self, modified_count=1):
        self.modified_count = modified_count


class _FakeDirtyQueueCollection:
    def __init__(self):
        self.docs = []

    async def find_one_and_update(self, query, update, upsert=False, return_document=None):
        for doc in self.docs:
            match = True
            for k, v in query.items():
                if isinstance(v, dict) and "$in" in v:
                    if doc.get(k) not in v["$in"]:
                        match = False
                        break
                elif doc.get(k) != v:
                    match = False
                    break
            if match:
                if "$set" in update:
                    doc.update(update["$set"])
                return doc
        if upsert and "$setOnInsert" in update:
            new_doc = dict(update["$setOnInsert"])
            self.docs.append(new_doc)
            return new_doc
        return None

    async def find_one(self, query, projection=None):
        for doc in self.docs:
            if all(doc.get(k) == v for k, v in query.items()):
                return doc
        return None

    async def update_one(self, query, update):
        for doc in self.docs:
            if all(doc.get(k) == v for k, v in query.items()):
                if "$set" in update:
                    doc.update(update["$set"])
                if "$unset" in update:
                    for k in update["$unset"]:
                        doc.pop(k, None)
                return _FakeUpdateResult(1)
        return _FakeUpdateResult(0)

    async def update_many(self, query, update):
        count = 0
        for doc in self.docs:
            if doc.get("status") == query.get("status") and doc.get("claimedAt") < query["claimedAt"]["$lt"]:
                if "$set" in update:
                    doc.update(update["$set"])
                if "$unset" in update:
                    for k in update["$unset"]:
                        doc.pop(k, None)
                count += 1
        return _FakeUpdateResult(count)


class _FakeDB:
    def __init__(self):
        self.attendance_dirty_queue = _FakeDirtyQueueCollection()


@pytest.mark.asyncio
async def test_dirty_queue_dedup_claim_fencing_retry_and_recovery():
    db = _FakeDB()
    svc = DirtyQueueService(db)

    # 1. Deduplication of active PENDING job
    id1 = await svc.push("EMP1", "E001", "2026-03-01", "2026-03-01", "Manual", "ADMIN")
    id2 = await svc.push("EMP1", "E001", "2026-03-01", "2026-03-01", "Manual", "ADMIN")
    assert id1 == id2
    assert len(db.attendance_dirty_queue.docs) == 1

    # 2. Atomic claim & worker fencing
    assert await svc.claim_record(id1, "worker-A") is True
    assert await svc.claim_record(id1, "worker-B") is False

    # Stale worker-B cannot complete worker-A's job
    await svc.mark_completed(id1, worker_id="worker-B")
    assert db.attendance_dirty_queue.docs[0]["status"] == "PROCESSING"

    # 3. Retry & backoff
    await svc.mark_failed(id1, "transient error", max_retries=3)
    assert db.attendance_dirty_queue.docs[0]["status"] == "PENDING"
    assert db.attendance_dirty_queue.docs[0]["attemptCount"] == 1

    # 4. Abandoned PROCESSING recovery
    db.attendance_dirty_queue.docs[0]["status"] = "PROCESSING"
    db.attendance_dirty_queue.docs[0]["claimedAt"] = datetime.now(timezone.utc) - timedelta(minutes=30)
    recovered = await svc.recover_abandoned_processing(stale_minutes=15)
    assert recovered == 1
    assert db.attendance_dirty_queue.docs[0]["status"] == "PENDING"
