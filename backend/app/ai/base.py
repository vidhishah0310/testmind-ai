from dataclasses import dataclass, field
from typing import Any, Dict, List, Literal, Optional, Protocol, Tuple

PROVENANCE_AI_GENERATED = "AI_GENERATED"

ProviderName = Literal["openai", "gemini"]
ApprovalStatus = Literal["PENDING", "APPROVED", "REJECTED"]
ValidationStatus = Literal["VALID", "VALID_WITH_WARNINGS", "INVALID"]

TestCategory = Literal[
    "happy_path",
    "boundary",
    "edge_case",
    "invalid_input",
    "exception_handling",
    "null_empty",
    "state_transition",
    "security_negative",
    "regression",
    "integration_mocked",
]

TEST_CATEGORIES: Tuple[TestCategory, ...] = (
    "happy_path",
    "boundary",
    "edge_case",
    "invalid_input",
    "exception_handling",
    "null_empty",
    "state_transition",
    "security_negative",
    "regression",
    "integration_mocked",
)

CATEGORY_DESCRIPTIONS: Dict[str, str] = {
    "happy_path": "Normal valid inputs and expected return values.",
    "boundary": "Off-by-one, zero, min/max, and single-element thresholds.",
    "edge_case": "Unusual valid shapes, Unicode, duplicates, and large/nested inputs.",
    "invalid_input": "Wrong types, malformed formats, and out-of-range arguments.",
    "exception_handling": "Explicitly raised exceptions and error-path contracts.",
    "null_empty": "None, empty strings/lists/dicts/sets, and whitespace-only values.",
    "state_transition": "Multi-step object, session, or workflow state changes.",
    "security_negative": "Injection payloads, traversal paths, and validation bypass attempts.",
    "regression": "Checks targeting high-complexity or static-analysis hotspot paths.",
    "integration_mocked": "Component interactions using unittest.mock/monkeypatch with no live I/O.",
}

# Approximate reference pricing (USD per 1M tokens) strictly for honest estimation.
# Unknown models return None instead of fabricating a cost.
_ESTIMATED_PRICING_PER_1M: Dict[str, Tuple[float, float]] = {
    "gpt-4o-mini": (0.15, 0.60),
    "gpt-4o": (2.50, 10.00),
    "gpt-4.1-mini": (0.40, 1.60),
    "gpt-4.1": (2.00, 8.00),
    "gpt-4.1-nano": (0.10, 0.40),
    "gemini-2.5-flash": (0.30, 2.50),
    "gemini-2.5-pro": (1.25, 10.00),
    "gemini-2.0-flash": (0.10, 0.40),
}


def estimate_cost_usd(
    model: str,
    prompt_tokens: Optional[int],
    completion_tokens: Optional[int],
) -> Optional[float]:
    if prompt_tokens is None or completion_tokens is None:
        return None
    normalized = (model or "").strip().lower()
    pricing = _ESTIMATED_PRICING_PER_1M.get(normalized)
    if pricing is None:
        # Match prefix variants such as dated snapshots (e.g. gpt-4o-mini-2024-07-18)
        for key, value in _ESTIMATED_PRICING_PER_1M.items():
            if normalized.startswith(f"{key}-"):
                pricing = value
                break
    if pricing is None:
        return None
    in_rate, out_rate = pricing
    cost = (prompt_tokens * in_rate + completion_tokens * out_rate) / 1_000_000.0
    return round(cost, 6)


class LLMProviderError(Exception):
    def __init__(
        self,
        code: str,
        message: str,
        status_code: int = 502,
        retry_count: int = 0,
        provider: str = "",
        model: str = "",
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.retry_count = retry_count
        self.provider = provider
        self.model = model


@dataclass(frozen=True)
class ProviderInfo:
    name: ProviderName
    display_name: str
    configured: bool
    available: bool
    default_model: str
    reason: Optional[str] = None


@dataclass(frozen=True)
class TargetSourceFile:
    path: str
    content: str
    line_count: int


@dataclass(frozen=True)
class TargetSymbolContext:
    file_path: str
    qualified_name: str
    kind: str
    signature: str
    start_line: int
    end_line: int
    cyclomatic_complexity: int
    docstring: Optional[str] = None


@dataclass(frozen=True)
class GenerationPromptPayload:
    system_prompt: str
    user_prompt: str
    prompt_sha256: str
    spec_sha256: Optional[str]
    nonce: str
    prompt_injection_flags: List[str] = field(default_factory=list)
    included_chars: int = 0


@dataclass(frozen=True)
class LLMUsage:
    prompt_tokens: Optional[int] = None
    completion_tokens: Optional[int] = None
    total_tokens: Optional[int] = None
    estimated_cost_usd: Optional[float] = None


@dataclass(frozen=True)
class LLMCallResult:
    provider: ProviderName
    model: str
    raw_text: str
    usage: LLMUsage
    latency_ms: float
    retry_count: int
    finish_reason: Optional[str] = None


@dataclass
class ValidatedCandidateTest:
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
    safety_warnings: List[str] = field(default_factory=list)
    validation_issues: List[str] = field(default_factory=list)
    validation_status: ValidationStatus = "INVALID"
    provenance: str = PROVENANCE_AI_GENERATED


@dataclass
class ValidationReport:
    summary: str
    imports: List[str]
    import_warnings: List[str]
    fixtures: str
    fixtures_valid: bool
    fixtures_warnings: List[str]
    candidates: List[ValidatedCandidateTest]
    assembled_code: str
    assembled_syntax_valid: bool
    assembled_syntax_error: Optional[str]
    parse_repair_applied: bool
    total_candidates: int
    valid_count: int
    warning_count: int
    invalid_count: int
    has_assertion_count: int
    safety_warning_count: int
    raw_parse_error: Optional[str] = None


class LLMProvider(Protocol):
    name: ProviderName
    display_name: str
    default_model: str

    def info(self) -> ProviderInfo: ...

    async def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        model: Optional[str] = None,
        max_tokens: int = 4096,
        timeout_seconds: int = 60,
        max_retries: int = 2,
    ) -> LLMCallResult: ...


def normalize_category(raw: Any) -> Tuple[TestCategory, bool]:
    if isinstance(raw, str):
        cleaned = raw.strip().lower().replace("-", "_").replace(" ", "_")
        if cleaned in TEST_CATEGORIES:
            return cleaned, True  # type: ignore[return-value]
    return "edge_case", False


def to_dict_safe(obj: Any) -> Dict[str, Any]:
    if isinstance(obj, dict):
        return obj
    return {}
