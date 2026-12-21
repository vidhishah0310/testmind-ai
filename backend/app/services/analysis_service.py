from collections import Counter
from dataclasses import asdict
from datetime import datetime, timezone
import math
import time
from typing import Any, Dict, List, Optional

from bson import ObjectId
from fastapi import status

from app.analysis.base import SourceFileInput
from app.analysis.ingestion import build_module_lookup
from app.analysis.registry import get_analyzer_for_file
from app.analysis.static_runner import run_static_analysis_tools
from app.core.config import Settings
from app.core.errors import AppError
from app.repositories.analysis_repository import AnalysisRepository
from app.repositories.project_repository import ProjectRepository
from app.repositories.source_repository import SourceRepository
from app.schemas.analysis import (
    AnalysisRunSummaryResponse,
    AnalysisSummaryMetrics,
    ClassSymbolResponse,
    FileMetricsResponse,
    FunctionSymbolResponse,
    ImportSymbolResponse,
    ParameterResponse,
    RunSymbolsResponse,
    StaticFindingResponse,
    StaticFindingsListResponse,
    ToolStatusResponse,
)
from app.schemas.common import PaginationMeta


def serialize_run_summary(doc: Dict[str, Any]) -> AnalysisRunSummaryResponse:
    summary = doc.get("summary") or {}
    return AnalysisRunSummaryResponse(
        id=str(doc["_id"]),
        project_id=str(doc["project_id"]),
        source_version_id=str(doc["source_version_id"]),
        version_number=doc["version_number"],
        state=doc["state"],
        stage=doc["stage"],
        progress_percent=doc.get("progress_percent", 0),
        tool_statuses=[ToolStatusResponse(**item) for item in doc.get("tool_statuses", [])],
        summary=AnalysisSummaryMetrics(**summary),
        error_message=doc.get("error_message"),
        started_at=doc["started_at"],
        completed_at=doc.get("completed_at"),
        duration_ms=doc.get("duration_ms", 0.0),
        created_at=doc["created_at"],
    )


def serialize_function(doc: Dict[str, Any]) -> FunctionSymbolResponse:
    return FunctionSymbolResponse(
        id=str(doc["_id"]),
        file_path=doc["file_path"],
        name=doc["name"],
        qualified_name=doc["qualified_name"],
        kind=doc["kind"],
        class_name=doc.get("class_name"),
        signature=doc["signature"],
        parameters=[ParameterResponse(**p) for p in doc.get("parameters", [])],
        return_annotation=doc.get("return_annotation"),
        decorators=doc.get("decorators", []),
        docstring=doc.get("docstring"),
        start_line=doc["start_line"],
        end_line=doc["end_line"],
        loc=doc["loc"],
        cyclomatic_complexity=doc["cyclomatic_complexity"],
        max_nesting_depth=doc["max_nesting_depth"],
        calls=doc.get("calls", []),
    )


def serialize_finding(doc: Dict[str, Any]) -> StaticFindingResponse:
    return StaticFindingResponse(
        id=str(doc["_id"]),
        finding_id=doc["finding_id"],
        file_path=doc["file_path"],
        line=doc["line"],
        column=doc.get("column"),
        end_line=doc.get("end_line"),
        severity=doc["severity"],
        raw_severity=doc["raw_severity"],
        detection_source=doc["detection_source"],
        rule_id=doc["rule_id"],
        description=doc["description"],
        evidence=doc.get("evidence", ""),
        suggested_remediation=doc.get("suggested_remediation", ""),
        provenance="STATIC_ANALYSIS",
    )


class AnalysisService:
    def __init__(
        self,
        projects: ProjectRepository,
        sources: SourceRepository,
        analyses: AnalysisRepository,
        settings: Settings,
    ) -> None:
        self.projects = projects
        self.sources = sources
        self.analyses = analyses
        self.settings = settings

    async def _require_project(self, owner_id: ObjectId, project_id: str) -> Dict[str, Any]:
        doc = await self.projects.get_by_id_for_owner(project_id=project_id, owner_id=owner_id)
        if doc is None:
            raise AppError(
                code="PROJECT_NOT_FOUND",
                message="Project was not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        return doc

    async def analyze_source_version(
        self,
        owner_id: ObjectId,
        project_id: str,
        source_version_id: Optional[str] = None,
    ) -> AnalysisRunSummaryResponse:
        project_doc = await self._require_project(owner_id, project_id)
        pid = project_doc["_id"]

        if source_version_id:
            version_doc = await self.sources.get_by_id_for_project(owner_id, pid, source_version_id)
        else:
            version_doc = await self.sources.get_latest_for_project(owner_id, pid)

        if version_doc is None:
            raise AppError(
                code="SOURCE_VERSION_NOT_FOUND",
                message="No source version found to analyze. Upload Python code first.",
                status_code=status.HTTP_404_NOT_FOUND,
            )

        run_doc = await self.analyses.create_run(
            owner_id=owner_id,
            project_id=pid,
            source_version_id=version_doc["_id"],
            version_number=version_doc["version_number"],
        )
        run_id = run_doc["_id"]
        run_started = time.perf_counter()

        try:
            await self.analyses.update_run(
                run_id,
                {"state": "ANALYZING", "stage": "AST_AND_STATIC_ANALYSIS", "progress_percent": 25},
            )

            source_files = [
                SourceFileInput(
                    path=f["path"],
                    content=f["content"],
                    sha256=f["sha256"],
                    size_bytes=f["size_bytes"],
                    line_count=f["line_count"],
                )
                for f in version_doc.get("files", [])
            ]
            module_lookup = build_module_lookup(source_files)

            ast_started = time.perf_counter()
            all_functions: List[Dict[str, Any]] = []
            all_classes: List[Dict[str, Any]] = []
            all_imports: List[Dict[str, Any]] = []
            all_file_metrics: List[Dict[str, Any]] = []
            all_findings: List[Dict[str, Any]] = []
            ast_finding_count = 0
            parsed_count = 0
            syntax_error_count = 0
            total_lines = 0
            non_empty_lines = 0
            comment_lines = 0
            complexities: List[int] = []

            for src in source_files:
                analyzer = get_analyzer_for_file(src.path)
                if analyzer is None:
                    continue
                res = analyzer.analyze_file(src, module_lookup)
                total_lines += res.total_lines
                non_empty_lines += res.non_empty_lines
                comment_lines += res.comment_lines
                if res.parse_ok:
                    parsed_count += 1
                else:
                    syntax_error_count += 1

                all_file_metrics.append(
                    {
                        "file_path": res.file_path,
                        "language": res.language,
                        "parse_ok": res.parse_ok,
                        "syntax_error": res.syntax_error,
                        "metrics": res.metrics,
                    }
                )

                for fn in res.functions:
                    complexities.append(fn.cyclomatic_complexity)
                    fn_dict = asdict(fn)
                    fn_dict.update(
                        {
                            "owner_id": owner_id,
                            "project_id": pid,
                            "source_version_id": version_doc["_id"],
                            "analysis_run_id": run_id,
                        }
                    )
                    all_functions.append(fn_dict)

                for cls in res.classes:
                    all_classes.append(asdict(cls))

                for imp in res.imports:
                    all_imports.append(asdict(imp))

                for finding in res.findings:
                    ast_finding_count += 1
                    f_dict = asdict(finding)
                    f_dict.update(
                        {
                            "owner_id": owner_id,
                            "project_id": pid,
                            "source_version_id": version_doc["_id"],
                            "analysis_run_id": run_id,
                        }
                    )
                    all_findings.append(f_dict)

            ast_duration_ms = round((time.perf_counter() - ast_started) * 1000, 2)
            tool_statuses: List[Dict[str, Any]] = [
                {
                    "tool": "ast",
                    "status": "completed",
                    "version": "stdlib-ast",
                    "duration_ms": ast_duration_ms,
                    "finding_count": ast_finding_count,
                    "message": None,
                }
            ]

            await self.analyses.update_run(
                run_id,
                {"state": "ANALYZING", "stage": "STATIC_TOOLS", "progress_percent": 65},
            )

            tool_findings, external_statuses = run_static_analysis_tools(
                source_files,
                timeout_seconds=self.settings.static_analysis_timeout_seconds,
            )
            for finding in tool_findings:
                f_dict = asdict(finding)
                f_dict.update(
                    {
                        "owner_id": owner_id,
                        "project_id": pid,
                        "source_version_id": version_doc["_id"],
                        "analysis_run_id": run_id,
                    }
                )
                all_findings.append(f_dict)
            for st in external_statuses:
                tool_statuses.append(asdict(st))

            await self.analyses.replace_functions(run_id, all_functions)
            await self.analyses.insert_findings(all_findings)

            sev_counts = dict(Counter(f["severity"] for f in all_findings))
            src_counts = dict(Counter(f["detection_source"] for f in all_findings))
            local_dep_count = sum(1 for imp in all_imports if imp.get("is_local_dependency"))

            summary = {
                "file_count": len(source_files),
                "parsed_file_count": parsed_count,
                "syntax_error_count": syntax_error_count,
                "total_lines": total_lines,
                "non_empty_lines": non_empty_lines,
                "comment_lines": comment_lines,
                "function_count": len(all_functions),
                "class_count": len(all_classes),
                "import_count": len(all_imports),
                "local_dependency_count": local_dep_count,
                "max_cyclomatic_complexity": max(complexities) if complexities else 0,
                "avg_cyclomatic_complexity": round(sum(complexities) / len(complexities), 2)
                if complexities
                else 0.0,
                "finding_count": len(all_findings),
                "findings_by_severity": sev_counts,
                "findings_by_source": src_counts,
            }

            completed_at = datetime.now(timezone.utc)
            duration_ms = round((time.perf_counter() - run_started) * 1000, 2)
            final_doc = await self.analyses.update_run(
                run_id,
                {
                    "state": "COMPLETED",
                    "stage": "COMPLETED",
                    "progress_percent": 100,
                    "tool_statuses": tool_statuses,
                    "classes": all_classes,
                    "imports": all_imports,
                    "file_metrics": all_file_metrics,
                    "summary": summary,
                    "completed_at": completed_at,
                    "duration_ms": duration_ms,
                },
            )
            await self.projects.increment_run_count(pid, owner_id)
            return serialize_run_summary(final_doc or run_doc)
        except Exception as exc:
            completed_at = datetime.now(timezone.utc)
            duration_ms = round((time.perf_counter() - run_started) * 1000, 2)
            await self.analyses.update_run(
                run_id,
                {
                    "state": "FAILED",
                    "stage": "FAILED",
                    "error_message": str(exc)[:500],
                    "completed_at": completed_at,
                    "duration_ms": duration_ms,
                },
            )
            if isinstance(exc, AppError):
                raise
            raise AppError(
                code="ANALYSIS_FAILED",
                message="Static analysis failed unexpectedly. Check run diagnostics for details.",
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            ) from exc

    async def list_runs(self, owner_id: ObjectId, project_id: str) -> List[AnalysisRunSummaryResponse]:
        project_doc = await self._require_project(owner_id, project_id)
        docs = await self.analyses.list_runs_for_project(owner_id, project_doc["_id"])
        return [serialize_run_summary(d) for d in docs]

    async def get_run(self, owner_id: ObjectId, run_id: str) -> AnalysisRunSummaryResponse:
        doc = await self.analyses.get_run_for_owner(run_id, owner_id)
        if doc is None:
            raise AppError(
                code="RUN_NOT_FOUND",
                message="Analysis run was not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        return serialize_run_summary(doc)

    async def get_run_symbols(
        self,
        owner_id: ObjectId,
        run_id: str,
        file_path: Optional[str] = None,
        search: Optional[str] = None,
    ) -> RunSymbolsResponse:
        run_doc = await self.analyses.get_run_for_owner(run_id, owner_id)
        if run_doc is None:
            raise AppError(
                code="RUN_NOT_FOUND",
                message="Analysis run was not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        fn_docs = await self.analyses.list_functions_for_run(
            run_id=run_doc["_id"],
            owner_id=owner_id,
            file_path=file_path,
            search=search,
        )
        classes = run_doc.get("classes", [])
        imports = run_doc.get("imports", [])
        file_metrics = run_doc.get("file_metrics", [])
        if file_path and file_path.strip():
            fp = file_path.strip()
            classes = [c for c in classes if c["file_path"] == fp]
            imports = [i for i in imports if i["file_path"] == fp]
            file_metrics = [m for m in file_metrics if m["file_path"] == fp]

        return RunSymbolsResponse(
            analysis_run_id=str(run_doc["_id"]),
            source_version_id=str(run_doc["source_version_id"]),
            functions=[serialize_function(f) for f in fn_docs],
            classes=[ClassSymbolResponse(**c) for c in classes],
            imports=[ImportSymbolResponse(**i) for i in imports],
            files=[FileMetricsResponse(**m) for m in file_metrics],
        )

    async def get_run_findings(
        self,
        owner_id: ObjectId,
        run_id: str,
        detection_source: Optional[str] = None,
        severity: Optional[str] = None,
        file_path: Optional[str] = None,
        search: Optional[str] = None,
        page: int = 1,
        page_size: int = 50,
    ) -> StaticFindingsListResponse:
        run_doc = await self.analyses.get_run_for_owner(run_id, owner_id)
        if run_doc is None:
            raise AppError(
                code="RUN_NOT_FOUND",
                message="Analysis run was not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        items, total = await self.analyses.list_findings_for_run(
            run_id=run_doc["_id"],
            owner_id=owner_id,
            detection_source=detection_source,
            severity=severity,
            file_path=file_path,
            search=search,
            page=page,
            page_size=page_size,
        )
        total_pages = math.ceil(total / page_size) if total > 0 else 0
        return StaticFindingsListResponse(
            items=[serialize_finding(d) for d in items],
            meta=PaginationMeta(page=page, page_size=page_size, total=total, total_pages=total_pages),
        )
