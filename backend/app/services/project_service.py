import math
from typing import Any, Dict, Optional

from bson import ObjectId
from fastapi import status
from pymongo.errors import DuplicateKeyError

from app.core.errors import AppError
from app.repositories.project_repository import ProjectRepository
from app.schemas.common import PaginationMeta
from app.schemas.project import (
    ProjectCreateRequest,
    ProjectListResponse,
    ProjectResponse,
    ProjectUpdateRequest,
)


def serialize_project(doc: Dict[str, Any]) -> ProjectResponse:
    return ProjectResponse(
        id=str(doc["_id"]),
        owner_id=str(doc["owner_id"]),
        name=doc["name"],
        description=doc.get("description", ""),
        language=doc.get("language", "python"),
        latest_version_number=doc.get("latest_version_number", 0),
        run_count=doc.get("run_count", 0),
        created_at=doc["created_at"],
        updated_at=doc["updated_at"],
    )


class ProjectService:
    def __init__(self, projects: ProjectRepository) -> None:
        self.projects = projects

    async def create_project(self, owner_id: ObjectId, payload: ProjectCreateRequest) -> ProjectResponse:
        try:
            doc = await self.projects.create(
                owner_id=owner_id,
                name=payload.name,
                description=payload.description,
                language=payload.language,
            )
        except DuplicateKeyError as exc:
            raise AppError(
                code="PROJECT_NAME_CONFLICT",
                message="You already have a project with this name.",
                status_code=status.HTTP_409_CONFLICT,
            ) from exc
        return serialize_project(doc)

    async def list_projects(
        self,
        owner_id: ObjectId,
        search: Optional[str] = None,
        page: int = 1,
        page_size: int = 20,
    ) -> ProjectListResponse:
        items, total = await self.projects.list_for_owner(
            owner_id=owner_id,
            search=search,
            page=page,
            page_size=page_size,
        )
        total_pages = math.ceil(total / page_size) if total > 0 else 0
        return ProjectListResponse(
            items=[serialize_project(doc) for doc in items],
            meta=PaginationMeta(page=page, page_size=page_size, total=total, total_pages=total_pages),
        )

    async def get_project(self, owner_id: ObjectId, project_id: str) -> ProjectResponse:
        doc = await self.projects.get_by_id_for_owner(project_id=project_id, owner_id=owner_id)
        if doc is None:
            raise AppError(
                code="PROJECT_NOT_FOUND",
                message="Project was not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        return serialize_project(doc)

    async def update_project(
        self,
        owner_id: ObjectId,
        project_id: str,
        payload: ProjectUpdateRequest,
    ) -> ProjectResponse:
        updates = payload.model_dump(exclude_none=True)
        if not updates:
            raise AppError(
                code="NO_CHANGES_PROVIDED",
                message="Provide at least one field to update.",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        try:
            doc = await self.projects.update_for_owner(
                project_id=project_id,
                owner_id=owner_id,
                updates=updates,
            )
        except DuplicateKeyError as exc:
            raise AppError(
                code="PROJECT_NAME_CONFLICT",
                message="You already have a project with this name.",
                status_code=status.HTTP_409_CONFLICT,
            ) from exc

        if doc is None:
            raise AppError(
                code="PROJECT_NOT_FOUND",
                message="Project was not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        return serialize_project(doc)

    async def delete_project(self, owner_id: ObjectId, project_id: str) -> None:
        deleted = await self.projects.delete_for_owner(project_id=project_id, owner_id=owner_id)
        if not deleted:
            raise AppError(
                code="PROJECT_NOT_FOUND",
                message="Project was not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
