from datetime import datetime
from typing import Dict, List, Literal, Optional

from pydantic import BaseModel, Field

from app.ai.base import (
    ApprovalStatus,
    ProviderName,
    TestCategory,
    ValidationStatus,
)


class ProviderInfoResponse(BaseModel):
    name: ProviderName
    display_name: str
    configured: bool
    available: bool
    default_model: str
    reason: Optional[str] = None


class ProvidersListResponse(BaseModel):
    default_provider: Optional[str] = None
    providers: List[ProviderInfoResponse]
    categories: List[TestCategory]
    category_descriptions: Dict[str, str]


class GenerateTestsRequest(BaseModel):
    provider: Optional[ProviderName] = None
    model: Optional[str] = Field(default=None, max_length=120)
    source_version_id: Optional[str] = None
    file_paths: List[str] = Field(default_factory=list, max_length=50)
    symbol_ids: List[str] = Field(default_factory=list, max_length=100)
    categories: List[TestCategory] = Field(
        default_factory=lambda: ["happy_path", "boundary", "edge_case", "invalid_input", "exception_handling"],
        min_length=1,
        max_length=10,
    )
    max_tests: int = Field(default=12, ge=1, le=30)
    behavioral_spec: str = Field(default="", max_length=12000)
    additional_context: str = Field(default="", max_length=4000)


class GeneratedTestItemResponse(BaseModel):
    id: str
    generation_run_id: str
    project_id: str
    source_version_id: str
    name: str
    category: TestCategory
    original_category: str
    target_file: str
    target_symbol: str
    description: str
    assertions_summary: str
    confidence_note: str
    code: str
    syntax_valid: bool
    has_assertions: bool
    assertion_count: int
    safety_warnings: List[str]
    validation_issues: List[str]
    validation_status: ValidationStatus
    approval_status: ApprovalStatus
    provenance: Literal["AI_GENERATED"] = "AI_GENERATED"
    approved_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime


class UpdateTestApprovalRequest(BaseModel):
    approval_status: ApprovalStatus


class TestValidationSummaryResponse(BaseModel):
    total_candidates: int
    valid_count: int
    warning_count: int
    invalid_count: int
    has_assertion_count: int
    safety_warning_count: int
    approved_count: int
    rejected_count: int
    pending_count: int
    parse_repair_applied: bool
    assembled_syntax_valid: bool
    assembled_syntax_error: Optional[str] = None
    raw_parse_error: Optional[str] = None


class LLMUsageResponse(BaseModel):
    prompt_tokens: Optional[int] = None
    completion_tokens: Optional[int] = None
    total_tokens: Optional[int] = None
    estimated_cost_usd: Optional[float] = None


class TestGenerationRunSummaryResponse(BaseModel):
    id: str
    project_id: str
    source_version_id: str
    version_number: int
    provider: str
    model: str
    status: Literal["COMPLETED", "FAILED"]
    provenance: Literal["AI_GENERATED"] = "AI_GENERATED"
    target_files: List[str]
    target_symbols: List[str]
    categories: List[str]
    max_tests: int
    behavioral_spec_present: bool
    spec_sha256: Optional[str] = None
    prompt_sha256: str
    prompt_injection_flags: List[str]
    summary: str
    usage: LLMUsageResponse
    latency_ms: float
    retry_count: int
    finish_reason: Optional[str] = None
    validation_summary: TestValidationSummaryResponse
    error_code: Optional[str] = None
    error_message: Optional[str] = None
    created_at: datetime
    completed_at: Optional[datetime] = None


class TestGenerationRunDetailResponse(TestGenerationRunSummaryResponse):
    behavioral_spec: str
    imports: List[str]
    import_warnings: List[str]
    fixtures: str
    fixtures_valid: bool
    fixtures_warnings: List[str]
    assembled_code: str
    approved_assembled_code: str
    approved_assembled_syntax_valid: bool
    tests: List[GeneratedTestItemResponse]


class UpdateTestApprovalResponse(BaseModel):
    test: GeneratedTestItemResponse
    approved_count: int
    rejected_count: int
    pending_count: int
    approved_assembled_code: str
    approved_assembled_syntax_valid: bool
