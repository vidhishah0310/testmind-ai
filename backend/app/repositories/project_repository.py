from datetime import datetime, timezone
import re
from typing import Any, Dict, List, Optional, Tuple

from bson import ObjectId
from pymongo import DESCENDING, ReturnDocument

from app.repositories.user_repository import parse_object_id


class ProjectRepository:
    def __init__(self, db: Any) -> None:
        self.db = db
        self.collection = db["projects"]

    async def create(self, owner_id: ObjectId, name: str, description: str, language: str) -> Dict[str, Any]:
        now = datetime.now(timezone.utc)
        clean_name = name.strip()
        doc: Dict[str, Any] = {
            "owner_id": owner_id,
            "name": clean_name,
            "name_normalized": clean_name.lower(),
            "description": description.strip(),
            "language": language,
            "latest_version_number": 0,
            "run_count": 0,
            "created_at": now,
            "updated_at": now,
        }
        result = await self.collection.insert_one(doc)
        doc["_id"] = result.inserted_id
        return doc

    async def get_by_id_for_owner(self, project_id: str, owner_id: ObjectId) -> Optional[Dict[str, Any]]:
        oid = parse_object_id(project_id)
        if oid is None:
            return None
        return await self.collection.find_one({"_id": oid, "owner_id": owner_id})

    async def list_for_owner(
        self,
        owner_id: ObjectId,
        search: Optional[str] = None,
        page: int = 1,
        page_size: int = 20,
    ) -> Tuple[List[Dict[str, Any]], int]:
        query: Dict[str, Any] = {"owner_id": owner_id}
        if search and search.strip():
            escaped = re.escape(search.strip())
            query["name"] = {"$regex": escaped, "$options": "i"}

        total = await self.collection.count_documents(query)
        skip = (page - 1) * page_size
        cursor = (
            self.collection.find(query)
            .sort("updated_at", DESCENDING)
            .skip(skip)
            .limit(page_size)
        )
        items = await cursor.to_list(length=page_size)
        return items, total

    async def update_for_owner(
        self,
        project_id: str,
        owner_id: ObjectId,
        updates: Dict[str, Any],
    ) -> Optional[Dict[str, Any]]:
        oid = parse_object_id(project_id)
        if oid is None:
            return None
        payload = dict(updates)
        if "name" in payload:
            clean_name = payload["name"].strip()
            payload["name"] = clean_name
            payload["name_normalized"] = clean_name.lower()
        payload["updated_at"] = datetime.now(timezone.utc)
        return await self.collection.find_one_and_update(
            {"_id": oid, "owner_id": owner_id},
            {"$set": payload},
            return_document=ReturnDocument.AFTER,
        )

    async def increment_version_number(self, project_id: ObjectId, owner_id: ObjectId) -> Optional[int]:
        doc = await self.collection.find_one_and_update(
            {"_id": project_id, "owner_id": owner_id},
            {
                "$inc": {"latest_version_number": 1},
                "$set": {"updated_at": datetime.now(timezone.utc)},
            },
            return_document=ReturnDocument.AFTER,
        )
        return int(doc["latest_version_number"]) if doc else None

    async def increment_run_count(self, project_id: ObjectId, owner_id: ObjectId) -> None:
        await self.collection.find_one_and_update(
            {"_id": project_id, "owner_id": owner_id},
            {
                "$inc": {"run_count": 1},
                "$set": {"updated_at": datetime.now(timezone.utc)},
            },
            return_document=ReturnDocument.AFTER,
        )

    async def delete_for_owner(self, project_id: str, owner_id: ObjectId) -> bool:
        oid = parse_object_id(project_id)
        if oid is None:
            return False
        result = await self.collection.delete_one({"_id": oid, "owner_id": owner_id})
        if result.deleted_count == 1:
            await self.db["source_versions"].delete_many({"project_id": oid, "owner_id": owner_id})
            await self.db["analysis_runs"].delete_many({"project_id": oid, "owner_id": owner_id})
            await self.db["functions"].delete_many({"project_id": oid, "owner_id": owner_id})
            await self.db["static_findings"].delete_many({"project_id": oid, "owner_id": owner_id})
            await self.db["test_generation_runs"].delete_many({"project_id": oid, "owner_id": owner_id})
            await self.db["generated_tests"].delete_many({"project_id": oid, "owner_id": owner_id})
            return True
        return False
