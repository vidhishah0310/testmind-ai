from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from bson import ObjectId
from fastapi import status

from app.ai.base import (
    CATEGORY_DESCRIPTIONS,
    PROVENANCE_AI_GENERATED,
    TEST_CATEGORIES,
    LLMProviderError,
    TargetSourceFile,
    TargetSymbolContext,
)
from app.ai.prompts import build_generation_prompt
from app.ai.providers import ProviderRegistry
from app.ai.validator import assemble_pytest_module, validate_and_assemble
from app.core.config import Settings
from app.core.errors import AppError
from app.repositories.analysis_repository import AnalysisRepository
from app.repositories.project_repository import ProjectRepository
from app.repositories.source_repository import SourceRepository
from app.repositories.test_generation_repository import TestGenerationRepository
from app.schemas.test_generation import (
    GenerateTestsRequest,
    GeneratedTestItemResponse,
    LLMUsageResponse,
    ProviderInfoResponse,
    ProvidersListResponse,
    TestGenerationRunDetailResponse,
    TestGenerationRunSummaryResponse,
    TestValidationSummaryResponse,
    UpdateTestApprovalResponse,
)


def _count_approvals(tests: List[Dict[str, Any]]) -> Tuple[int, int, int]:
    approved = sum(1 for t in tests if t.get("approval_status") == "APPROVED")
    rejected = sum(1 for t in tests if t.get("approval_status") == "REJECTED")
    pending = len(tests) - approved - rejected
    return approved, rejected, pending


def _serialize_test(doc: Dict[str, Any]) -> GeneratedTestItemResponse:
    return GeneratedTestItemResponse(
        id=str(doc["_id"]),
        generation_run_id=str(doc["generation_run_id"]),
        project_id=str(doc["project_id"]),
        source_version_id=str(doc["source_version_id"]),
        name=doc["name"],
        category=doc["category"],
        original_category=doc.get("original_category", doc["category"]),
        target_file=doc.get("target_file", ""),
        target_symbol=doc.get("target_symbol", ""),
        description=doc.get("description", ""),
        assertions_summary=doc.get("assertions_summary", ""),
        confidence_note=doc.get("confidence_note", ""),
        code=doc.get("code", ""),
        syntax_valid=bool(doc.get("syntax_valid", False)),
        has_assertions=bool(doc.get("has_assertions", False)),
        assertion_count=int(doc.get("assertion_count", 0)),
        safety_warnings=list(doc.get("safety_warnings", [])),
        validation_issues=list(doc.get("validation_issues", [])),
        validation_status=doc.get("validation_status", "INVALID"),
        approval_status=doc.get("approval_status", "PENDING"),
        provenance=PROVENANCE_AI_GENERATED,
        approved_at=doc.get("approved_at"),
        created_at=doc["created_at"],
        updated_at=doc["updated_at"],
    )


def _serialize_run_summary(doc: Dict[str, Any]) -> TestGenerationRunSummaryResponse:
    usage = doc.get("usage") or {}
    vs = doc.get("validation_summary") or {}
    return TestGenerationRunSummaryResponse(
        id=str(doc["_id"]),
        project_id=str(doc["project_id"]),
        source_version_id=str(doc["source_version_id"]),
        version_number=int(doc["version_number"]),
        provider=doc["provider"],
        model=doc["model"],
        status=doc["status"],
        provenance=PROVENANCE_AI_GENERATED,
        target_files=list(doc.get("target_files", [])),
        target_symbols=list(doc.get("target_symbols", [])),
        categories=list(doc.get("categories", [])),
        max_tests=int(doc.get("max_tests", 12)),
        behavioral_spec_present=bool(doc.get("behavioral_spec_present", False)),
        spec_sha256=doc.get("spec_sha256"),
        prompt_sha256=doc.get("prompt_sha256", ""),
        prompt_injection_flags=list(doc.get("prompt_injection_flags", [])),
        summary=doc.get("summary", ""),
        usage=LLMUsageResponse(
            prompt_tokens=usage.get("prompt_tokens"),
            completion_tokens=usage.get("completion_tokens"),
            total_tokens=usage.get("total_tokens"),
            estimated_cost_usd=usage.get("estimated_cost_usd"),
        ),
        latency_ms=float(doc.get("latency_ms", 0.0)),
        retry_count=int(doc.get("retry_count", 0)),
        finish_reason=doc.get("finish_reason"),
        validation_summary=TestValidationSummaryResponse(
            total_candidates=int(vs.get("total_candidates", 0)),
            valid_count=int(vs.get("valid_count", 0)),
            warning_count=int(vs.get("warning_count", 0)),
            invalid_count=int(vs.get("invalid_count", 0)),
            has_assertion_count=int(vs.get("has_assertion_count", 0)),
            safety_warning_count=int(vs.get("safety_warning_count", 0)),
            approved_count=int(vs.get("approved_count", 0)),
            rejected_count=int(vs.get("rejected_count", 0)),
            pending_count=int(vs.get("pending_count", 0)),
            parse_repair_applied=bool(vs.get("parse_repair_applied", False)),
            assembled_syntax_valid=bool(vs.get("assembled_syntax_valid", False)),
            assembled_syntax_error=vs.get("assembled_syntax_error"),
            raw_parse_error=vs.get("raw_parse_error"),
        ),
        error_code=doc.get("error_code"),
        error_message=doc.get("error_message"),
        created_at=doc["created_at"],
        completed_at=doc.get("completed_at"),
    )


def _serialize_run_detail(doc: Dict[str, Any], test_docs: List[Dict[str, Any]]) -> TestGenerationRunDetailResponse:
    summary = _serialize_run_summary(doc)
    approved_count, rejected_count, pending_count = _count_approvals(test_docs)
    summary.validation_summary.approved_count = approved_count
    summary.validation_summary.rejected_count = rejected_count
    summary.validation_summary.pending_count = pending_count

    approved_code, approved_ok, _ = assemble_pytest_module(
        provider=doc["provider"],
        model=doc["model"],
        source_version_number=int(doc["version_number"]),
        imports=list(doc.get("imports", ["import pytest"])),
        fixtures=doc.get("fixtures", ""),
        candidates=test_docs,
        fixtures_valid=bool(doc.get("fixtures_valid", True)),
        approved_only=True,
    )

    return TestGenerationRunDetailResponse(
        **summary.model_dump(),
        behavioral_spec=doc.get("behavioral_spec", ""),
        imports=list(doc.get("imports", ["import pytest"])),
        import_warnings=list(doc.get("import_warnings", [])),
        fixtures=doc.get("fixtures", ""),
        fixtures_valid=bool(doc.get("fixtures_valid", True)),
        fixtures_warnings=list(doc.get("fixtures_warnings", [])),
        assembled_code=doc.get("assembled_code", ""),
        approved_assembled_code=approved_code,
        approved_assembled_syntax_valid=approved_ok,
        tests=[_serialize_test(t) for t in test_docs],
    )


class TestGenerationService:
    def __init__(
        self,
        projects: ProjectRepository,
        sources: SourceRepository,
        analyses: AnalysisRepository,
        test_gens: TestGenerationRepository,
        registry: ProviderRegistry,
        settings: Settings,
    ) -> None:
        self.projects = projects
        self.sources = sources
        self.analyses = analyses
        self.test_gens = test_gens
        self.registry = registry
        self.settings = settings

    def list_providers(self) -> ProvidersListResponse:
        infos = self.registry.list_providers()
        return ProvidersListResponse(
            default_provider=self.registry.resolve_default_provider(),
            providers=[
                ProviderInfoResponse(
                    name=p.name,
                    display_name=p.display_name,
                    configured=p.configured,
                    available=p.available,
                    default_model=p.default_model,
                    reason=p.reason,
                )
                for p in infos
            ],
            categories=list(TEST_CATEGORIES),
            category_descriptions=dict(CATEGORY_DESCRIPTIONS),
        )

    async def _require_project(self, owner_id: ObjectId, project_id: str) -> Dict[str, Any]:
        project = await self.projects.get_by_id_for_owner(project_id, owner_id)
        if project is None:
            raise AppError(
                code="PROJECT_NOT_FOUND",
                message="Project was not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        return project

    async def _load_target_symbols(
        self,
        owner_id: ObjectId,
        project_id: ObjectId,
        source_version_id: ObjectId,
        target_paths: List[str],
        requested_symbol_ids: List[str],
    ) -> List[TargetSymbolContext]:
        runs = await self.analyses.list_runs_for_project(owner_id, project_id, limit=25)
        matching_run = next(
            (r for r in runs if r.get("source_version_id") == source_version_id and r.get("state") == "COMPLETED"),
            None,
        )
        if matching_run is None:
            return []

        raw_funcs = await self.analyses.list_functions_for_run(matching_run["_id"], owner_id)
        path_set = set(target_paths)
        id_set = set(requested_symbol_ids)

        selected: List[TargetSymbolContext] = []
        for fn in raw_funcs:
            if id_set:
                if str(fn["_id"]) not in id_set:
                    continue
            elif fn.get("file_path") not in path_set:
                continue
            selected.append(
                TargetSymbolContext(
                    file_path=fn.get("file_path", ""),
                    qualified_name=fn.get("qualified_name", fn.get("name", "")),
                    kind=fn.get("kind", "function"),
                    signature=fn.get("signature", ""),
                    start_line=int(fn.get("start_line", 0)),
                    end_line=int(fn.get("end_line", 0)),
                    cyclomatic_complexity=int(fn.get("cyclomatic_complexity", 1)),
                    docstring=fn.get("docstring"),
                )
            )
        return selected

    async def generate_tests(
        self,
        owner_id: ObjectId,
        project_id: str,
        payload: GenerateTestsRequest,
    ) -> TestGenerationRunDetailResponse:
        project = await self._require_project(owner_id, project_id)

        if payload.source_version_id:
            version = await self.sources.get_by_id_for_project(owner_id, project["_id"], payload.source_version_id)
        else:
            version = await self.sources.get_latest_for_project(owner_id, project["_id"])

        if version is None:
            raise AppError(
                code="SOURCE_VERSION_NOT_FOUND",
                message="No source version is available for this project. Upload Python source code first.",
                status_code=status.HTTP_404_NOT_FOUND,
            )

        provider_name = payload.provider or self.registry.resolve_default_provider()
        if not provider_name:
            raise AppError(
                code="NO_PROVIDER_AVAILABLE",
                message="No AI provider is configured. Set OPENAI_API_KEY or GEMINI_API_KEY in backend/.env.",
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        try:
            provider = self.registry.get_provider(provider_name)
        except LLMProviderError as exc:
            raise AppError(code=exc.code, message=exc.message, status_code=exc.status_code) from exc

        info = provider.info()
        if not info.available:
            raise AppError(
                code="PROVIDER_UNAVAILABLE",
                message=info.reason or f"AI provider '{info.display_name}' is unavailable.",
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        target_model = (payload.model or "").strip() or info.default_model

        all_files = version.get("files", [])
        if payload.file_paths:
            wanted = {p.strip() for p in payload.file_paths if p.strip()}
            selected_raw_files = [f for f in all_files if f.get("path") in wanted]
            if not selected_raw_files:
                raise AppError(
                    code="TARGET_FILE_NOT_FOUND",
                    message="None of the requested file paths exist in the selected source version.",
                    status_code=status.HTTP_400_BAD_REQUEST,
                )
        else:
            selected_raw_files = list(all_files)

        total_chars = sum(len(f.get("content", "")) for f in selected_raw_files)
        if total_chars > self.settings.llm_max_source_chars:
            raise AppError(
                code="SOURCE_TOO_LARGE_FOR_PROMPT",
                message=(
                    f"Selected source ({total_chars} chars) exceeds the prompt limit of "
                    f"{self.settings.llm_max_source_chars} chars. Select fewer files."
                ),
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        target_files = [
            TargetSourceFile(
                path=f["path"],
                content=f.get("content", ""),
                line_count=int(f.get("line_count", 0)),
            )
            for f in selected_raw_files
        ]
        target_paths = [f.path for f in target_files]
        symbols = await self._load_target_symbols(
            owner_id=owner_id,
            project_id=project["_id"],
            source_version_id=version["_id"],
            target_paths=target_paths,
            requested_symbol_ids=payload.symbol_ids,
        )

        # Preserve deduplicated requested categories in original order
        categories = list(dict.fromkeys(payload.categories))
        prompt = build_generation_prompt(
            files=target_files,
            symbols=symbols,
            categories=categories,
            max_tests=payload.max_tests,
            behavioral_spec=payload.behavioral_spec,
            additional_context=payload.additional_context,
        )

        now = datetime.now(timezone.utc)
        base_run_doc: Dict[str, Any] = {
            "owner_id": owner_id,
            "project_id": project["_id"],
            "source_version_id": version["_id"],
            "version_number": int(version["version_number"]),
            "provider": info.name,
            "model": target_model,
            "provenance": PROVENANCE_AI_GENERATED,
            "target_files": target_paths,
            "target_symbols": [s.qualified_name for s in symbols],
            "categories": categories,
            "max_tests": payload.max_tests,
            "behavioral_spec_present": bool(payload.behavioral_spec.strip()),
            "behavioral_spec": payload.behavioral_spec.strip(),
            "spec_sha256": prompt.spec_sha256,
            "prompt_sha256": prompt.prompt_sha256,
            "prompt_injection_flags": prompt.prompt_injection_flags,
            "created_at": now,
        }

        try:
            call_result = await provider.generate_json(
                system_prompt=prompt.system_prompt,
                user_prompt=prompt.user_prompt,
                model=target_model,
                max_tokens=self.settings.llm_max_tokens,
                timeout_seconds=self.settings.llm_timeout_seconds,
                max_retries=self.settings.llm_max_retries,
            )
        except LLMProviderError as exc:
            # Record failed generation honestly for research reproducibility
            failed_doc: Dict[str, Any] = {
                **base_run_doc,
                "status": "FAILED",
                "summary": "",
                "imports": ["import pytest"],
                "import_warnings": [],
                "fixtures": "",
                "fixtures_valid": True,
                "fixtures_warnings": [],
                "assembled_code": "",
                "usage": {
                    "prompt_tokens": None,
                    "completion_tokens": None,
                    "total_tokens": None,
                    "estimated_cost_usd": None,
                },
                "latency_ms": 0.0,
                "retry_count": exc.retry_count,
                "finish_reason": None,
                "validation_summary": {
                    "total_candidates": 0,
                    "valid_count": 0,
                    "warning_count": 0,
                    "invalid_count": 0,
                    "has_assertion_count": 0,
                    "safety_warning_count": 0,
                    "approved_count": 0,
                    "rejected_count": 0,
                    "pending_count": 0,
                    "parse_repair_applied": False,
                    "assembled_syntax_valid": False,
                    "assembled_syntax_error": None,
                    "raw_parse_error": None,
                },
                "error_code": exc.code,
                "error_message": exc.message,
                "completed_at": datetime.now(timezone.utc),
            }
            await self.test_gens.create_run(failed_doc)
            raise AppError(code=exc.code, message=exc.message, status_code=exc.status_code) from exc

        report = validate_and_assemble(
            raw_text=call_result.raw_text,
            provider=call_result.provider,
            model=call_result.model,
            source_version_number=int(version["version_number"]),
            default_target_file=target_paths[0] if target_paths else "",
        )

        completed_at = datetime.now(timezone.utc)
        run_status = "FAILED" if report.raw_parse_error and report.total_candidates == 0 else "COMPLETED"
        run_doc: Dict[str, Any] = {
            **base_run_doc,
            "model": call_result.model,
            "status": run_status,
            "summary": report.summary,
            "imports": report.imports,
            "import_warnings": report.import_warnings,
            "fixtures": report.fixtures,
            "fixtures_valid": report.fixtures_valid,
            "fixtures_warnings": report.fixtures_warnings,
            "assembled_code": report.assembled_code,
            "usage": {
                "prompt_tokens": call_result.usage.prompt_tokens,
                "completion_tokens": call_result.usage.completion_tokens,
                "total_tokens": call_result.usage.total_tokens,
                "estimated_cost_usd": call_result.usage.estimated_cost_usd,
            },
            "latency_ms": call_result.latency_ms,
            "retry_count": call_result.retry_count,
            "finish_reason": call_result.finish_reason,
            "validation_summary": {
                "total_candidates": report.total_candidates,
                "valid_count": report.valid_count,
                "warning_count": report.warning_count,
                "invalid_count": report.invalid_count,
                "has_assertion_count": report.has_assertion_count,
                "safety_warning_count": report.safety_warning_count,
                "approved_count": 0,
                "rejected_count": 0,
                "pending_count": report.total_candidates,
                "parse_repair_applied": report.parse_repair_applied,
                "assembled_syntax_valid": report.assembled_syntax_valid,
                "assembled_syntax_error": report.assembled_syntax_error,
                "raw_parse_error": report.raw_parse_error,
            },
            "error_code": "INVALID_LLM_JSON" if run_status == "FAILED" else None,
            "error_message": report.raw_parse_error if run_status == "FAILED" else None,
            "completed_at": completed_at,
        }
        stored_run = await self.test_gens.create_run(run_doc)

        candidate_docs: List[Dict[str, Any]] = []
        for candidate in report.candidates:
            candidate_docs.append(
                {
                    "owner_id": owner_id,
                    "project_id": project["_id"],
                    "source_version_id": version["_id"],
                    "generation_run_id": stored_run["_id"],
                    "name": candidate.name,
                    "category": candidate.category,
                    "original_category": candidate.original_category,
                    "target_file": candidate.target_file,
                    "target_symbol": candidate.target_symbol,
                    "description": candidate.description,
                    "assertions_summary": candidate.assertions_summary,
                    "confidence_note": candidate.confidence_note,
                    "code": candidate.code,
                    "syntax_valid": candidate.syntax_valid,
                    "has_assertions": candidate.has_assertions,
                    "assertion_count": candidate.assertion_count,
                    "safety_warnings": candidate.safety_warnings,
                    "validation_issues": candidate.validation_issues,
                    "validation_status": candidate.validation_status,
                    "approval_status": "PENDING",
                    "provenance": PROVENANCE_AI_GENERATED,
                    "approved_at": None,
                    "created_at": completed_at,
                    "updated_at": completed_at,
                }
            )
        stored_tests = await self.test_gens.insert_tests(candidate_docs)
        return _serialize_run_detail(stored_run, stored_tests)

    async def list_runs(
        self,
        owner_id: ObjectId,
        project_id: str,
    ) -> List[TestGenerationRunSummaryResponse]:
        project = await self._require_project(owner_id, project_id)
        docs = await self.test_gens.list_runs_for_project(owner_id, project["_id"])
        return [_serialize_run_summary(d) for d in docs]

    async def get_run(
        self,
        owner_id: ObjectId,
        run_id: str,
    ) -> TestGenerationRunDetailResponse:
        run_doc = await self.test_gens.get_run_for_owner(run_id, owner_id)
        if run_doc is None:
            raise AppError(
                code="TEST_GENERATION_RUN_NOT_FOUND",
                message="Test generation run was not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        test_docs = await self.test_gens.list_tests_for_run(run_doc["_id"], owner_id)
        return _serialize_run_detail(run_doc, test_docs)

    async def update_test_approval(
        self,
        owner_id: ObjectId,
        test_id: str,
        approval_status: str,
    ) -> UpdateTestApprovalResponse:
        updated = await self.test_gens.update_approval_for_owner(test_id, owner_id, approval_status)
        if updated is None:
            raise AppError(
                code="GENERATED_TEST_NOT_FOUND",
                message="Generated test candidate was not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )

        run_doc = await self.test_gens.runs.find_one({"_id": updated["generation_run_id"], "owner_id": owner_id})
        if run_doc is None:
            raise AppError(
                code="TEST_GENERATION_RUN_NOT_FOUND",
                message="Parent test generation run was not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )

        all_tests = await self.test_gens.list_tests_for_run(run_doc["_id"], owner_id)
        approved_count, rejected_count, pending_count = _count_approvals(all_tests)
        await self.test_gens.update_run_approval_counts(
            run_doc["_id"],
            approved_count=approved_count,
            rejected_count=rejected_count,
            pending_count=pending_count,
        )

        approved_code, approved_ok, _ = assemble_pytest_module(
            provider=run_doc["provider"],
            model=run_doc["model"],
            source_version_number=int(run_doc["version_number"]),
            imports=list(run_doc.get("imports", ["import pytest"])),
            fixtures=run_doc.get("fixtures", ""),
            candidates=all_tests,
            fixtures_valid=bool(run_doc.get("fixtures_valid", True)),
            approved_only=True,
        )
        return UpdateTestApprovalResponse(
            test=_serialize_test(updated),
            approved_count=approved_count,
            rejected_count=rejected_count,
            pending_count=pending_count,
            approved_assembled_code=approved_code,
            approved_assembled_syntax_valid=approved_ok,
        )
