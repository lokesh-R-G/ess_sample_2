from typing import List, Optional
from datetime import datetime, timedelta, timezone
import uuid
from motor.motor_asyncio import AsyncIOMotorDatabase
from pymongo import ReturnDocument
from app.attendance_v2.models.dirty_queue import AttendanceDirtyQueueModel

class DirtyQueueService:
    def __init__(self, db: AsyncIOMotorDatabase):
        self.db = db
        self.collection = self.db.attendance_dirty_queue

    def _utc_now(self):
        return datetime.now(timezone.utc)

    async def push(self, employee_id: str, employee_code: str, from_date: str, to_date: str, reason: str, trigger: str, machine_id: str = None):
        """Push a new record to the dirty queue, deduplicating active PENDING/PROCESSING jobs."""
        dirty_id = str(uuid.uuid4())
        now = self._utc_now()
        model = AttendanceDirtyQueueModel(
            dirtyId=dirty_id,
            employeeId=employee_id,
            employeeCode=employee_code,
            machineId=machine_id,
            fromDate=from_date,
            toDate=to_date,
            reason=reason,
            trigger=trigger,
            status="PENDING",
            createdAt=now
        )
        doc = model.model_dump() if hasattr(model, "model_dump") else model.dict()
        doc["attemptCount"] = 0
        existing_or_new = await self.collection.find_one_and_update(
            {
                "employeeId": employee_id,
                "fromDate": from_date,
                "toDate": to_date,
                "status": {"$in": ["PENDING", "PROCESSING"]},
            },
            {"$setOnInsert": doc},
            upsert=True,
            return_document=ReturnDocument.AFTER,
        )
        return existing_or_new.get("dirtyId", dirty_id)

    async def get_pending_records(self, limit: int = 100) -> List[AttendanceDirtyQueueModel]:
        """Fetch pending records ready for processing (respecting retry backoff)."""
        now = self._utc_now()
        query = {
            "status": "PENDING",
            "$or": [
                {"nextRetryAt": {"$exists": False}},
                {"nextRetryAt": None},
                {"nextRetryAt": {"$lte": now}},
            ],
        }
        cursor = self.collection.find(query).sort("createdAt", 1).limit(limit)
        records = await cursor.to_list(length=limit)
        return [AttendanceDirtyQueueModel(**r) for r in records]

    async def claim_record(self, dirty_id: str, worker_id: str) -> bool:
        """Atomically claim a PENDING record with a worker fencing token."""
        res = await self.collection.find_one_and_update(
            {"dirtyId": dirty_id, "status": "PENDING"},
            {"$set": {"status": "PROCESSING", "claimToken": worker_id, "claimedAt": self._utc_now()}},
            return_document=ReturnDocument.AFTER,
        )
        return res is not None

    async def mark_processing(self, dirty_id: str):
        await self.collection.update_one(
            {"dirtyId": dirty_id},
            {"$set": {"status": "PROCESSING", "claimedAt": self._utc_now()}}
        )

    async def mark_completed(self, dirty_id: str, worker_id: Optional[str] = None):
        query = {"dirtyId": dirty_id}
        if worker_id is not None:
            query["claimToken"] = worker_id
        await self.collection.update_one(
            query,
            {"$set": {"status": "COMPLETED", "processedAt": self._utc_now()}}
        )

    async def mark_failed(self, dirty_id: str, error: str, max_retries: int = 3):
        now = self._utc_now()
        doc = await self.collection.find_one({"dirtyId": dirty_id}, {"attemptCount": 1})
        attempts = (doc.get("attemptCount", 0) if doc else 0) + 1
        if attempts < max_retries:
            backoff_minutes = 2 ** attempts
            await self.collection.update_one(
                {"dirtyId": dirty_id},
                {
                    "$set": {
                        "status": "PENDING",
                        "attemptCount": attempts,
                        "lastError": error,
                        "nextRetryAt": now + timedelta(minutes=backoff_minutes),
                    },
                    "$unset": {"claimToken": "", "claimedAt": ""},
                },
            )
        else:
            await self.collection.update_one(
                {"dirtyId": dirty_id},
                {"$set": {"status": "FAILED", "attemptCount": attempts, "processedAt": now, "error": error}},
            )

    async def recover_abandoned_processing(self, stale_minutes: int = 15) -> int:
        """Reset stale PROCESSING jobs back to PENDING for recovery."""
        cutoff = self._utc_now() - timedelta(minutes=stale_minutes)
        res = await self.collection.update_many(
            {"status": "PROCESSING", "claimedAt": {"$lt": cutoff}},
            {"$set": {"status": "PENDING"}, "$unset": {"claimToken": "", "claimedAt": ""}},
        )
        return res.modified_count
