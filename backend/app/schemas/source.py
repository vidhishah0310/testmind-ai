from datetime import datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, Field

from app.schemas.analysis import AnalysisRunSummaryResponse

IngestionMethod = Literal["file_upload", "zip_upload", "paste"]


class SourceFileManifest(BaseModel):
    path: str
    sha256: str
    size_bytes: int
    line_count: int


class SourceFileWithContent(SourceFileManifest):
    content: str


class SourcePasteRequest(BaseModel):
    filename: str = Field(default="main.py", min_length=4, max_length=240)
    content: str = Field(min_length=1, max_length=1_048_576)
    label: str = Field(default="", max_length=120)
    auto_analyze: bool = True


class SourceVersionResponse(BaseModel):
    id: str
    project_id: str
    version_number: int
    label: str
    ingestion_method: IngestionMethod
    content_sha256: str
    file_count: int
    total_bytes: int
    skipped_files: List[str]
    files: List[SourceFileManifest]
    created_at: datetime


class SourceVersionDetailResponse(SourceVersionResponse):
    file_contents: Optional[List[SourceFileWithContent]] = None


class SourceFileContentResponse(BaseModel):
    source_version_id: str
    version_number: int
    path: str
    sha256: str
    size_bytes: int
    line_count: int
    content: str


class SourceIngestionResponse(BaseModel):
    source_version: SourceVersionResponse
    analysis_run: Optional[AnalysisRunSummaryResponse] = None
