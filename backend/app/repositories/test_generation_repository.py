from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from bson import ObjectId
from pymongo import ASCENDING, DESCENDING, ReturnDocument

from app.repositories.user_repository import parse_object_id


class TestGenerationRepository:
    def __init__(self, db: Any) -> None:
        self.runs = db["test_generation_runs"]
        self.tests = db["generated_tests"]

    async def create_run(self, doc: Dict[str, Any]) -> Dict[str, Any]:
        result = await self.runs.insert_one(doc)
        doc["_id"] = result.inserted_id
        return doc

    async def get_run_for_owner(self, run_id: str, owner_id: ObjectId) -> Optional[Dict[str, Any]]:
        oid = parse_object_id(run_id)
        if oid is None:
            return None
        return await self.runs.find_one({"_id": oid, "owner_id": owner_id})

    async def list_runs_for_project(
        self,
        owner_id: ObjectId,
        project_id: ObjectId,
        limit: int = 50,
    ) -> List[Dict[str, Any]]:
        cursor = self.runs.find(
            {"owner_id": owner_id, "project_id": project_id},
            {"assembled_code": 0, "fixtures": 0, "behavioral_spec": 0},
        ).sort("created_at", DESCENDING).limit(limit)
        return await cursor.to_list(length=limit)

    async def insert_tests(self, docs: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        if not docs:
            return []
        ids = await self.tests.insert_many(docs)
        inserted_ids = getattr(ids, "inserted_ids", None)
        if inserted_ids is None:
            # Compatibility with FakeCollection returning list[ObjectId]
            inserted_ids = ids
        for doc, oid in zip(docs, inserted_ids):
            doc["_id"] = oid
        return docs

    async def list_tests_for_run(self, run_id: ObjectId, owner_id: ObjectId) -> List[Dict[str, Any]]:
        cursor = self.tests.find(
            {"generation_run_id": run_id, "owner_id": owner_id}
        ).sort([("created_at", ASCENDING), ("name", ASCENDING)])
        return await cursor.to_list(length=200)

    async def get_test_for_owner(self, test_id: str, owner_id: ObjectId) -> Optional[Dict[str, Any]]:
        oid = parse_object_id(test_id)
        if oid is None:
            return None
        return await self.tests.find_one({"_id": oid, "owner_id": owner_id})

    async def update_approval_for_owner(
        self,
        test_id: str,
        owner_id: ObjectId,
        approval_status: str,
    ) -> Optional[Dict[str, Any]]:
        oid = parse_object_id(test_id)
        if oid is None:
            return None
        now = datetime.now(timezone.utc)
        updates: Dict[str, Any] = {
            "approval_status": approval_status,
            "updated_at": now,
            "approved_at": now if approval_status == "APPROVED" else None,
        }
        return await self.tests.find_one_and_update(
            {"_id": oid, "owner_id": owner_id},
            {"$set": updates},
            return_document=ReturnDocument.AFTER,
        )

    async def update_run_approval_counts(
        self,
        run_id: ObjectId,
        approved_count: int,
        rejected_count: int,
        pending_count: int,
    ) -> None:
        await self.runs.find_one_and_update(
            {"_id": run_id},
            {
                "$set": {
                    "validation_summary.approved_count": approved_count,
                    "validation_summary.rejected_count": rejected_count,
                    "validation_summary.pending_count": pending_count,
                }
            },
            return_document=ReturnDocument.AFTER,
        )
