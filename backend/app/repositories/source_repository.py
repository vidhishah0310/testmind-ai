from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from bson import ObjectId
from pymongo import DESCENDING

from app.analysis.ingestion import IngestedSnapshot
from app.repositories.user_repository import parse_object_id


class SourceRepository:
    def __init__(self, db: Any) -> None:
        self.collection = db["source_versions"]

    async def create_snapshot(
        self,
        owner_id: ObjectId,
        project_id: ObjectId,
        version_number: int,
        ingestion_method: str,
        label: str,
        snapshot: IngestedSnapshot,
    ) -> Dict[str, Any]:
        now = datetime.now(timezone.utc)
        doc: Dict[str, Any] = {
            "owner_id": owner_id,
            "project_id": project_id,
            "version_number": version_number,
            "label": label.strip(),
            "ingestion_method": ingestion_method,
            "content_sha256": snapshot.content_sha256,
            "file_count": len(snapshot.files),
            "total_bytes": snapshot.total_bytes,
            "skipped_files": snapshot.skipped_files,
            "files": [
                {
                    "path": f.path,
                    "content": f.content,
                    "sha256": f.sha256,
                    "size_bytes": f.size_bytes,
                    "line_count": f.line_count,
                }
                for f in snapshot.files
            ],
            "immutable": True,
            "created_at": now,
        }
        result = await self.collection.insert_one(doc)
        doc["_id"] = result.inserted_id
        return doc

    async def list_for_project(self, owner_id: ObjectId, project_id: ObjectId) -> List[Dict[str, Any]]:
        cursor = self.collection.find(
            {"owner_id": owner_id, "project_id": project_id},
            {"files.content": 0},
        ).sort("version_number", DESCENDING)
        return await cursor.to_list(length=200)

    async def get_by_id_for_project(
        self,
        owner_id: ObjectId,
        project_id: ObjectId,
        version_id: str,
    ) -> Optional[Dict[str, Any]]:
        oid = parse_object_id(version_id)
        if oid is None:
            return None
        return await self.collection.find_one(
            {"_id": oid, "owner_id": owner_id, "project_id": project_id}
        )

    async def get_latest_for_project(
        self,
        owner_id: ObjectId,
        project_id: ObjectId,
    ) -> Optional[Dict[str, Any]]:
        cursor = self.collection.find({"owner_id": owner_id, "project_id": project_id}).sort(
            "version_number", DESCENDING
        ).limit(1)
        items = await cursor.to_list(length=1)
        return items[0] if items else None
