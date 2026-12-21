from typing import Any, Dict, List, Optional, Tuple

from bson import ObjectId
from fastapi import status

from app.analysis.ingestion import (
    IngestedSnapshot,
    IngestionLimits,
    ingest_pasted_source,
    ingest_python_files,
    ingest_zip_archive,
)
from app.core.config import Settings
from app.core.errors import AppError
from app.repositories.project_repository import ProjectRepository
from app.repositories.source_repository import SourceRepository
from app.schemas.source import (
    SourceFileContentResponse,
    SourceFileManifest,
    SourceFileWithContent,
    SourceIngestionResponse,
    SourceVersionDetailResponse,
    SourceVersionResponse,
)
from app.services.analysis_service import AnalysisService


def _serialize_manifest(f: Dict[str, Any]) -> SourceFileManifest:
    return SourceFileManifest(
        path=f["path"],
        sha256=f["sha256"],
        size_bytes=f["size_bytes"],
        line_count=f["line_count"],
    )


def serialize_source_version(doc: Dict[str, Any]) -> SourceVersionResponse:
    return SourceVersionResponse(
        id=str(doc["_id"]),
        project_id=str(doc["project_id"]),
        version_number=doc["version_number"],
        label=doc.get("label", ""),
        ingestion_method=doc["ingestion_method"],
        content_sha256=doc["content_sha256"],
        file_count=doc["file_count"],
        total_bytes=doc["total_bytes"],
        skipped_files=doc.get("skipped_files", []),
        files=[_serialize_manifest(f) for f in doc.get("files", [])],
        created_at=doc["created_at"],
    )


class SourceService:
    def __init__(
        self,
        projects: ProjectRepository,
        sources: SourceRepository,
        analyses: AnalysisService,
        settings: Settings,
    ) -> None:
        self.projects = projects
        self.sources = sources
        self.analyses = analyses
        self.settings = settings

    def _limits(self) -> IngestionLimits:
        return IngestionLimits(
            max_file_bytes=self.settings.max_source_file_bytes,
            max_upload_bytes=self.settings.max_upload_bytes,
            max_uncompressed_bytes=self.settings.max_uncompressed_bytes,
            max_files=self.settings.max_snapshot_files,
            max_compression_ratio=self.settings.max_zip_compression_ratio,
        )

    async def _require_project(self, owner_id: ObjectId, project_id: str) -> Dict[str, Any]:
        doc = await self.projects.get_by_id_for_owner(project_id=project_id, owner_id=owner_id)
        if doc is None:
            raise AppError(
                code="PROJECT_NOT_FOUND",
                message="Project was not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        return doc

    async def _persist_and_optionally_analyze(
        self,
        owner_id: ObjectId,
        project_doc: Dict[str, Any],
        ingestion_method: str,
        label: str,
        snapshot: IngestedSnapshot,
        auto_analyze: bool,
    ) -> SourceIngestionResponse:
        pid = project_doc["_id"]
        version_number = await self.projects.increment_version_number(pid, owner_id)
        if version_number is None:
            raise AppError(
                code="PROJECT_NOT_FOUND",
                message="Project was not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        version_doc = await self.sources.create_snapshot(
            owner_id=owner_id,
            project_id=pid,
            version_number=version_number,
            ingestion_method=ingestion_method,
            label=label or f"Version {version_number}",
            snapshot=snapshot,
        )
        run_summary = None
        if auto_analyze:
            run_summary = await self.analyses.analyze_source_version(
                owner_id=owner_id,
                project_id=str(pid),
                source_version_id=str(version_doc["_id"]),
            )
        return SourceIngestionResponse(
            source_version=serialize_source_version(version_doc),
            analysis_run=run_summary,
        )

    async def ingest_uploaded_files(
        self,
        owner_id: ObjectId,
        project_id: str,
        files: List[Tuple[str, bytes]],
        label: str = "",
        auto_analyze: bool = True,
    ) -> SourceIngestionResponse:
        project_doc = await self._require_project(owner_id, project_id)
        limits = self._limits()

        if not files:
            raise AppError(
                code="NO_FILES_PROVIDED",
                message="Upload a Python (.py) file or a ZIP (.zip) archive.",
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        if len(files) == 1 and files[0][0].lower().endswith(".zip"):
            snapshot = ingest_zip_archive(files[0][1], limits=limits)
            method = "zip_upload"
        elif any(name.lower().endswith(".zip") for name, _ in files):
            raise AppError(
                code="MIXED_UPLOAD_NOT_SUPPORTED",
                message="Upload either a single ZIP archive or one or more Python (.py) files.",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        else:
            snapshot = ingest_python_files(files, limits=limits)
            method = "file_upload"

        return await self._persist_and_optionally_analyze(
            owner_id=owner_id,
            project_doc=project_doc,
            ingestion_method=method,
            label=label,
            snapshot=snapshot,
            auto_analyze=auto_analyze,
        )

    async def ingest_pasted_code(
        self,
        owner_id: ObjectId,
        project_id: str,
        filename: str,
        content: str,
        label: str = "",
        auto_analyze: bool = True,
    ) -> SourceIngestionResponse:
        project_doc = await self._require_project(owner_id, project_id)
        snapshot = ingest_pasted_source(filename, content, limits=self._limits())
        return await self._persist_and_optionally_analyze(
            owner_id=owner_id,
            project_doc=project_doc,
            ingestion_method="paste",
            label=label,
            snapshot=snapshot,
            auto_analyze=auto_analyze,
        )

    async def list_versions(self, owner_id: ObjectId, project_id: str) -> List[SourceVersionResponse]:
        project_doc = await self._require_project(owner_id, project_id)
        docs = await self.sources.list_for_project(owner_id, project_doc["_id"])
        return [serialize_source_version(d) for d in docs]

    async def get_version(
        self,
        owner_id: ObjectId,
        project_id: str,
        version_id: str,
        include_content: bool = False,
    ) -> SourceVersionDetailResponse:
        project_doc = await self._require_project(owner_id, project_id)
        doc = await self.sources.get_by_id_for_project(owner_id, project_doc["_id"], version_id)
        if doc is None:
            raise AppError(
                code="SOURCE_VERSION_NOT_FOUND",
                message="Source version was not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        base = serialize_source_version(doc)
        contents = (
            [SourceFileWithContent(**f) for f in doc.get("files", [])] if include_content else None
        )
        return SourceVersionDetailResponse(**base.model_dump(), file_contents=contents)

    async def get_file_content(
        self,
        owner_id: ObjectId,
        project_id: str,
        version_id: str,
        file_path: str,
    ) -> SourceFileContentResponse:
        project_doc = await self._require_project(owner_id, project_id)
        doc = await self.sources.get_by_id_for_project(owner_id, project_doc["_id"], version_id)
        if doc is None:
            raise AppError(
                code="SOURCE_VERSION_NOT_FOUND",
                message="Source version was not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        for item in doc.get("files", []):
            if item["path"] == file_path:
                return SourceFileContentResponse(
                    source_version_id=str(doc["_id"]),
                    version_number=doc["version_number"],
                    path=item["path"],
                    sha256=item["sha256"],
                    size_bytes=item["size_bytes"],
                    line_count=item["line_count"],
                    content=item["content"],
                )
        raise AppError(
            code="FILE_NOT_FOUND",
            message=f"File '{file_path}' does not exist in this source version.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
