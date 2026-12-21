from typing import Any, Dict, List, Optional, Tuple

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile, status

from app.api.deps import get_analysis_service, get_current_user, get_source_service
from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.schemas.analysis import (
    AnalysisRunSummaryResponse,
    AnalyzeProjectRequest,
    RunSymbolsResponse,
    StaticFindingsListResponse,
)
from app.schemas.source import (
    SourceFileContentResponse,
    SourceIngestionResponse,
    SourcePasteRequest,
    SourceVersionDetailResponse,
    SourceVersionResponse,
)
from app.services.analysis_service import AnalysisService
from app.services.source_service import SourceService

router = APIRouter(tags=["Source Intelligence"])


@router.post(
    "/projects/{project_id}/upload",
    response_model=SourceIngestionResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_source(
    project_id: str,
    files: List[UploadFile] = File(...),
    label: str = Form(default="", max_length=120),
    auto_analyze: bool = Form(default=True),
    current_user: Dict[str, Any] = Depends(get_current_user),
    source_service: SourceService = Depends(get_source_service),
    settings: Settings = Depends(get_settings),
) -> SourceIngestionResponse:
    if len(files) > settings.max_snapshot_files:
        raise AppError(
            code="TOO_MANY_FILES",
            message=f"Upload exceeds the maximum of {settings.max_snapshot_files} files.",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    read_items: List[Tuple[str, bytes]] = []
    max_single_read = settings.max_upload_bytes
    total_read = 0
    for upload in files:
        filename = upload.filename or ""
        raw = await upload.read(max_single_read + 1)
        if len(raw) > max_single_read:
            raise AppError(
                code="UPLOAD_TOO_LARGE",
                message=f"File '{filename}' exceeds the {max_single_read} byte upload limit.",
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            )
        total_read += len(raw)
        if total_read > settings.max_upload_bytes:
            raise AppError(
                code="UPLOAD_TOO_LARGE",
                message=f"Combined upload exceeds the {settings.max_upload_bytes} byte limit.",
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            )
        read_items.append((filename, raw))

    return await source_service.ingest_uploaded_files(
        owner_id=current_user["_id"],
        project_id=project_id,
        files=read_items,
        label=label,
        auto_analyze=auto_analyze,
    )


@router.post(
    "/projects/{project_id}/source/paste",
    response_model=SourceIngestionResponse,
    status_code=status.HTTP_201_CREATED,
)
async def paste_source(
    project_id: str,
    payload: SourcePasteRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    source_service: SourceService = Depends(get_source_service),
) -> SourceIngestionResponse:
    return await source_service.ingest_pasted_code(
        owner_id=current_user["_id"],
        project_id=project_id,
        filename=payload.filename,
        content=payload.content,
        label=payload.label,
        auto_analyze=payload.auto_analyze,
    )


@router.get("/projects/{project_id}/versions", response_model=List[SourceVersionResponse])
async def list_versions(
    project_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    source_service: SourceService = Depends(get_source_service),
) -> List[SourceVersionResponse]:
    return await source_service.list_versions(owner_id=current_user["_id"], project_id=project_id)


@router.get("/projects/{project_id}/versions/{version_id}", response_model=SourceVersionDetailResponse)
async def get_version(
    project_id: str,
    version_id: str,
    include_content: bool = Query(default=False),
    current_user: Dict[str, Any] = Depends(get_current_user),
    source_service: SourceService = Depends(get_source_service),
) -> SourceVersionDetailResponse:
    return await source_service.get_version(
        owner_id=current_user["_id"],
        project_id=project_id,
        version_id=version_id,
        include_content=include_content,
    )


@router.get(
    "/projects/{project_id}/versions/{version_id}/file",
    response_model=SourceFileContentResponse,
)
async def get_version_file(
    project_id: str,
    version_id: str,
    path: str = Query(..., min_length=1, max_length=240),
    current_user: Dict[str, Any] = Depends(get_current_user),
    source_service: SourceService = Depends(get_source_service),
) -> SourceFileContentResponse:
    return await source_service.get_file_content(
        owner_id=current_user["_id"],
        project_id=project_id,
        version_id=version_id,
        file_path=path,
    )


@router.post(
    "/projects/{project_id}/analyze",
    response_model=AnalysisRunSummaryResponse,
    status_code=status.HTTP_201_CREATED,
)
async def analyze_project(
    project_id: str,
    payload: AnalyzeProjectRequest | None = None,
    current_user: Dict[str, Any] = Depends(get_current_user),
    analysis_service: AnalysisService = Depends(get_analysis_service),
) -> AnalysisRunSummaryResponse:
    return await analysis_service.analyze_source_version(
        owner_id=current_user["_id"],
        project_id=project_id,
        source_version_id=payload.source_version_id if payload else None,
    )


@router.get("/projects/{project_id}/runs", response_model=List[AnalysisRunSummaryResponse])
async def list_project_runs(
    project_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    analysis_service: AnalysisService = Depends(get_analysis_service),
) -> List[AnalysisRunSummaryResponse]:
    return await analysis_service.list_runs(owner_id=current_user["_id"], project_id=project_id)


@router.get("/runs/{run_id}", response_model=AnalysisRunSummaryResponse)
async def get_run(
    run_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    analysis_service: AnalysisService = Depends(get_analysis_service),
) -> AnalysisRunSummaryResponse:
    return await analysis_service.get_run(owner_id=current_user["_id"], run_id=run_id)


@router.get("/runs/{run_id}/symbols", response_model=RunSymbolsResponse)
async def get_run_symbols(
    run_id: str,
    file_path: Optional[str] = Query(default=None, max_length=240),
    search: Optional[str] = Query(default=None, max_length=120),
    current_user: Dict[str, Any] = Depends(get_current_user),
    analysis_service: AnalysisService = Depends(get_analysis_service),
) -> RunSymbolsResponse:
    return await analysis_service.get_run_symbols(
        owner_id=current_user["_id"],
        run_id=run_id,
        file_path=file_path,
        search=search,
    )


@router.get("/runs/{run_id}/findings", response_model=StaticFindingsListResponse)
async def get_run_findings(
    run_id: str,
    detection_source: Optional[str] = Query(default=None, pattern="^(ast|ruff|bandit|semgrep)$"),
    severity: Optional[str] = Query(default=None, pattern="^(LOW|MEDIUM|HIGH|CRITICAL)$"),
    file_path: Optional[str] = Query(default=None, max_length=240),
    search: Optional[str] = Query(default=None, max_length=120),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    current_user: Dict[str, Any] = Depends(get_current_user),
    analysis_service: AnalysisService = Depends(get_analysis_service),
) -> StaticFindingsListResponse:
    return await analysis_service.get_run_findings(
        owner_id=current_user["_id"],
        run_id=run_id,
        detection_source=detection_source,
        severity=severity,
        file_path=file_path,
        search=search,
        page=page,
        page_size=page_size,
    )
