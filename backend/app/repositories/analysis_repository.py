from datetime import datetime, timezone
import re
from typing import Any, Dict, List, Optional, Tuple

from bson import ObjectId
from pymongo import ASCENDING, DESCENDING, ReturnDocument

from app.repositories.user_repository import parse_object_id


class AnalysisRepository:
    def __init__(self, db: Any) -> None:
        self.runs = db["analysis_runs"]
        self.functions = db["functions"]
        self.findings = db["static_findings"]

    async def create_run(
        self,
        owner_id: ObjectId,
        project_id: ObjectId,
        source_version_id: ObjectId,
        version_number: int,
    ) -> Dict[str, Any]:
        now = datetime.now(timezone.utc)
        doc: Dict[str, Any] = {
            "owner_id": owner_id,
            "project_id": project_id,
            "source_version_id": source_version_id,
            "version_number": version_number,
            "state": "QUEUED",
            "stage": "QUEUED",
            "progress_percent": 0,
            "tool_statuses": [],
            "classes": [],
            "imports": [],
            "file_metrics": [],
            "summary": {
                "file_count": 0,
                "parsed_file_count": 0,
                "syntax_error_count": 0,
                "total_lines": 0,
                "non_empty_lines": 0,
                "comment_lines": 0,
                "function_count": 0,
                "class_count": 0,
                "import_count": 0,
                "local_dependency_count": 0,
                "max_cyclomatic_complexity": 0,
                "avg_cyclomatic_complexity": 0.0,
                "finding_count": 0,
                "findings_by_severity": {},
                "findings_by_source": {},
            },
            "error_message": None,
            "started_at": now,
            "completed_at": None,
            "duration_ms": 0.0,
            "created_at": now,
        }
        result = await self.runs.insert_one(doc)
        doc["_id"] = result.inserted_id
        return doc

    async def update_run(self, run_id: ObjectId, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        return await self.runs.find_one_and_update(
            {"_id": run_id},
            {"$set": updates},
            return_document=ReturnDocument.AFTER,
        )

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
            {"classes": 0, "imports": 0, "file_metrics": 0},
        ).sort("created_at", DESCENDING).limit(limit)
        return await cursor.to_list(length=limit)

    async def replace_functions(self, run_id: ObjectId, docs: List[Dict[str, Any]]) -> None:
        if docs:
            await self.functions.insert_many(docs)

    async def list_functions_for_run(
        self,
        run_id: ObjectId,
        owner_id: ObjectId,
        file_path: Optional[str] = None,
        search: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        query: Dict[str, Any] = {"analysis_run_id": run_id, "owner_id": owner_id}
        if file_path and file_path.strip():
            query["file_path"] = file_path.strip()
        if search and search.strip():
            escaped = re.escape(search.strip())
            query["qualified_name"] = {"$regex": escaped, "$options": "i"}
        cursor = self.functions.find(query).sort([("file_path", ASCENDING), ("start_line", ASCENDING)])
        return await cursor.to_list(length=500)

    async def insert_findings(self, docs: List[Dict[str, Any]]) -> None:
        if docs:
            await self.findings.insert_many(docs)

    async def list_findings_for_run(
        self,
        run_id: ObjectId,
        owner_id: ObjectId,
        detection_source: Optional[str] = None,
        severity: Optional[str] = None,
        file_path: Optional[str] = None,
        search: Optional[str] = None,
        page: int = 1,
        page_size: int = 50,
    ) -> Tuple[List[Dict[str, Any]], int]:
        query: Dict[str, Any] = {"analysis_run_id": run_id, "owner_id": owner_id}
        if detection_source and detection_source.strip():
            query["detection_source"] = detection_source.strip().lower()
        if severity and severity.strip():
            query["severity"] = severity.strip().upper()
        if file_path and file_path.strip():
            query["file_path"] = file_path.strip()
        if search and search.strip():
            escaped = re.escape(search.strip())
            query["description"] = {"$regex": escaped, "$options": "i"}

        total = await self.findings.count_documents(query)
        skip = (page - 1) * page_size
        cursor = (
            self.findings.find(query)
            .sort([("file_path", ASCENDING), ("line", ASCENDING)])
            .skip(skip)
            .limit(page_size)
        )
        items = await cursor.to_list(length=page_size)
        return items, total
