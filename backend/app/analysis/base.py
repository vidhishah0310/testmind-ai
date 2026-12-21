from dataclasses import dataclass, field
from typing import Any, Dict, List, Literal, Optional, Protocol

SeverityLevel = Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]
DetectionSource = Literal["ast", "ruff", "bandit", "semgrep"]
ToolStatusValue = Literal["completed", "unavailable", "failed", "timed_out"]


@dataclass(frozen=True)
class SourceFileInput:
    path: str
    content: str
    sha256: str
    size_bytes: int
    line_count: int


@dataclass(frozen=True)
class ParameterInfo:
    name: str
    kind: str
    annotation: Optional[str] = None
    has_default: bool = False


@dataclass(frozen=True)
class ParsedFunction:
    file_path: str
    name: str
    qualified_name: str
    kind: Literal["function", "async_function", "method", "async_method"]
    class_name: Optional[str]
    signature: str
    parameters: List[ParameterInfo]
    return_annotation: Optional[str]
    decorators: List[str]
    docstring: Optional[str]
    start_line: int
    end_line: int
    loc: int
    cyclomatic_complexity: int
    max_nesting_depth: int
    calls: List[str] = field(default_factory=list)


@dataclass(frozen=True)
class ParsedClass:
    file_path: str
    name: str
    bases: List[str]
    docstring: Optional[str]
    start_line: int
    end_line: int
    method_names: List[str] = field(default_factory=list)


@dataclass(frozen=True)
class ParsedImport:
    file_path: str
    module: Optional[str]
    names: List[str]
    level: int
    line: int
    is_local_dependency: bool = False
    resolved_path: Optional[str] = None


@dataclass(frozen=True)
class StaticFindingRecord:
    finding_id: str
    file_path: str
    line: int
    column: Optional[int]
    end_line: Optional[int]
    severity: SeverityLevel
    raw_severity: str
    detection_source: DetectionSource
    rule_id: str
    description: str
    evidence: str
    suggested_remediation: str
    provenance: Literal["STATIC_ANALYSIS"] = "STATIC_ANALYSIS"


@dataclass(frozen=True)
class ToolRunStatus:
    tool: DetectionSource
    status: ToolStatusValue
    version: Optional[str]
    duration_ms: float
    finding_count: int
    message: Optional[str] = None


@dataclass
class FileAnalysisResult:
    file_path: str
    language: str
    parse_ok: bool
    syntax_error: Optional[str]
    total_lines: int
    non_empty_lines: int
    comment_lines: int
    functions: List[ParsedFunction] = field(default_factory=list)
    classes: List[ParsedClass] = field(default_factory=list)
    imports: List[ParsedImport] = field(default_factory=list)
    findings: List[StaticFindingRecord] = field(default_factory=list)
    metrics: Dict[str, Any] = field(default_factory=dict)


class CodeAnalyzer(Protocol):
    """Extensible analyzer contract to support Tree-sitter / additional languages later."""

    language: str

    def supports(self, file_path: str) -> bool:
        ...

    def analyze_file(
        self,
        source_file: SourceFileInput,
        known_module_paths: Dict[str, str],
    ) -> FileAnalysisResult:
        ...
