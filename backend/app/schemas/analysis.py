from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field

from app.schemas.common import PaginationMeta

RunState = Literal[
    "QUEUED",
    "ANALYZING",
    "GENERATING",
    "VALIDATING",
    "EXECUTING",
    "EVALUATING",
    "COMPLETED",
    "FAILED",
    "CANCELLED",
    "TIMED_OUT",
]

SeverityLevel = Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]
DetectionSource = Literal["ast", "ruff", "bandit", "semgrep"]
ToolStatusValue = Literal["completed", "unavailable", "failed", "timed_out"]


class AnalyzeProjectRequest(BaseModel):
    source_version_id: Optional[str] = None


class ToolStatusResponse(BaseModel):
    tool: DetectionSource
    status: ToolStatusValue
    version: Optional[str] = None
    duration_ms: float
    finding_count: int
    message: Optional[str] = None


class AnalysisSummaryMetrics(BaseModel):
    file_count: int
    parsed_file_count: int
    syntax_error_count: int
    total_lines: int
    non_empty_lines: int
    comment_lines: int
    function_count: int
    class_count: int
    import_count: int
    local_dependency_count: int
    max_cyclomatic_complexity: int
    avg_cyclomatic_complexity: float
    finding_count: int
    findings_by_severity: Dict[str, int]
    findings_by_source: Dict[str, int]


class AnalysisRunSummaryResponse(BaseModel):
    id: str
    project_id: str
    source_version_id: str
    version_number: int
    state: RunState
    stage: str
    progress_percent: int = Field(ge=0, le=100)
    tool_statuses: List[ToolStatusResponse]
    summary: AnalysisSummaryMetrics
    error_message: Optional[str] = None
    started_at: datetime
    completed_at: Optional[datetime] = None
    duration_ms: float
    created_at: datetime


class ParameterResponse(BaseModel):
    name: str
    kind: str
    annotation: Optional[str] = None
    has_default: bool = False


class FunctionSymbolResponse(BaseModel):
    id: str
    file_path: str
    name: str
    qualified_name: str
    kind: Literal["function", "async_function", "method", "async_method"]
    class_name: Optional[str] = None
    signature: str
    parameters: List[ParameterResponse]
    return_annotation: Optional[str] = None
    decorators: List[str]
    docstring: Optional[str] = None
    start_line: int
    end_line: int
    loc: int
    cyclomatic_complexity: int
    max_nesting_depth: int
    calls: List[str]


class ClassSymbolResponse(BaseModel):
    file_path: str
    name: str
    bases: List[str]
    docstring: Optional[str] = None
    start_line: int
    end_line: int
    method_names: List[str]


class ImportSymbolResponse(BaseModel):
    file_path: str
    module: Optional[str] = None
    names: List[str]
    level: int
    line: int
    is_local_dependency: bool
    resolved_path: Optional[str] = None


class FileMetricsResponse(BaseModel):
    file_path: str
    language: str
    parse_ok: bool
    syntax_error: Optional[str] = None
    metrics: Dict[str, Any]


class RunSymbolsResponse(BaseModel):
    analysis_run_id: str
    source_version_id: str
    functions: List[FunctionSymbolResponse]
    classes: List[ClassSymbolResponse]
    imports: List[ImportSymbolResponse]
    files: List[FileMetricsResponse]


class StaticFindingResponse(BaseModel):
    id: str
    finding_id: str
    file_path: str
    line: int
    column: Optional[int] = None
    end_line: Optional[int] = None
    severity: SeverityLevel
    raw_severity: str
    detection_source: DetectionSource
    rule_id: str
    description: str
    evidence: str
    suggested_remediation: str
    provenance: Literal["STATIC_ANALYSIS"] = "STATIC_ANALYSIS"


class StaticFindingsListResponse(BaseModel):
    items: List[StaticFindingResponse]
    meta: PaginationMeta
