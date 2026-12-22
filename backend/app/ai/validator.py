import ast
import json
import re
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from app.ai.base import (
    PROVENANCE_AI_GENERATED,
    ValidatedCandidateTest,
    ValidationReport,
    ValidationStatus,
    normalize_category,
)

# Imports flagged statically as risky inside generated unit tests.
# They are NOT executed on FastAPI; warnings assist human review before Phase 4 execution.
_UNSAFE_ROOT_MODULES: Set[str] = {
    "subprocess",
    "socket",
    "urllib",
    "requests",
    "httpx",
    "aiohttp",
    "shutil",
    "ctypes",
    "pickle",
    "marshal",
    "pty",
    "paramiko",
    "ftplib",
    "telnetlib",
}

_UNSAFE_CALL_NAMES: Set[str] = {"eval", "exec", "compile", "__import__"}

_UNSAFE_ATTR_CALLS: Set[str] = {
    "os.system",
    "os.popen",
    "os.remove",
    "os.unlink",
    "os.rmdir",
    "os.execv",
    "os.execve",
    "shutil.rmtree",
    "subprocess.run",
    "subprocess.Popen",
    "subprocess.call",
    "subprocess.check_output",
}

_FENCE_RE = re.compile(r"```(?:json)?\s*([\s\S]*?)\s*```", re.IGNORECASE)


def parse_llm_json(raw_text: str) -> Tuple[Optional[Dict[str, Any]], bool, Optional[str]]:
    """Parse JSON safely, optionally stripping markdown fences if a provider wrapped output."""
    text = (raw_text or "").strip()
    if not text:
        return None, False, "Provider returned an empty response."

    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            return parsed, False, None
        return None, False, "Provider JSON root must be an object."
    except json.JSONDecodeError:
        pass

    match = _FENCE_RE.search(text)
    if match:
        candidate = match.group(1).strip()
        try:
            parsed = json.loads(candidate)
            if isinstance(parsed, dict):
                return parsed, True, None
        except json.JSONDecodeError:
            pass

    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end > start:
        candidate = text[start : end + 1]
        try:
            parsed = json.loads(candidate)
            if isinstance(parsed, dict):
                return parsed, True, None
        except json.JSONDecodeError as exc:
            return None, True, f"Failed to parse JSON after repair attempt: {exc.msg}"

    return None, False, "Provider response could not be parsed as valid JSON."


def _dotted_name(node: ast.AST) -> Optional[str]:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        parent = _dotted_name(node.value)
        return f"{parent}.{node.attr}" if parent else None
    return None


def _inspect_ast_safety_and_assertions(tree: ast.AST) -> Tuple[int, List[str]]:
    assertion_count = 0
    warnings: List[str] = []
    seen_warnings: Set[str] = set()

    def add_warning(msg: str) -> None:
        if msg not in seen_warnings:
            seen_warnings.add(msg)
            warnings.append(msg)

    for node in ast.walk(tree):
        if isinstance(node, ast.Assert):
            assertion_count += 1
        elif isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split(".", 1)[0]
                if root in _UNSAFE_ROOT_MODULES:
                    add_warning(f"Imports potentially unsafe module `{alias.name}`.")
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                root = node.module.split(".", 1)[0]
                if root in _UNSAFE_ROOT_MODULES:
                    add_warning(f"Imports from potentially unsafe module `{node.module}`.")
        elif isinstance(node, ast.Call):
            dotted = _dotted_name(node.func)
            if dotted in _UNSAFE_CALL_NAMES:
                add_warning(f"Calls dynamic execution builtin `{dotted}()`." )
            elif dotted in _UNSAFE_ATTR_CALLS:
                add_warning(f"Calls potentially unsafe function `{dotted}()`." )
            elif dotted == "open" and len(node.args) >= 2 and isinstance(node.args[1], ast.Constant):
                mode = str(node.args[1].value)
                if any(ch in mode for ch in ("w", "a", "x", "+")):
                    add_warning(f"Uses `open(..., {mode!r})` with write mode.")

            if dotted in {"pytest.raises", "pytest.warns", "pytest.fail"}:
                assertion_count += 1
            elif isinstance(node.func, ast.Attribute) and node.func.attr.startswith("assert"):
                assertion_count += 1
            elif isinstance(node.func, ast.Name) and node.func.id in {"raises", "warns"}:
                assertion_count += 1

    return assertion_count, warnings


def _extract_test_functions(tree: ast.AST) -> List[str]:
    names: List[str] = []
    for node in getattr(tree, "body", []):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test_"):
            names.append(node.name)
        elif isinstance(node, ast.ClassDef) and node.name.startswith("Test"):
            for item in node.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and item.name.startswith("test_"):
                    names.append(f"{node.name}.{item.name}")
    return names


def _validate_imports(raw_imports: Any) -> Tuple[List[str], List[str]]:
    clean_imports: List[str] = []
    warnings: List[str] = []
    seen: Set[str] = set()

    if not isinstance(raw_imports, list):
        return ["import pytest"], []

    for item in raw_imports:
        if not isinstance(item, str):
            continue
        line = item.strip()
        if not line or line in seen:
            continue
        try:
            tree = ast.parse(line)
        except SyntaxError as exc:
            warnings.append(f"Skipped invalid import line `{line}`: {exc.msg}")
            continue
        if not tree.body or not all(isinstance(stmt, (ast.Import, ast.ImportFrom)) for stmt in tree.body):
            warnings.append(f"Skipped non-import statement in imports list: `{line}`")
            continue
        _, safety = _inspect_ast_safety_and_assertions(tree)
        warnings.extend(safety)
        clean_imports.append(line)
        seen.add(line)

    if "import pytest" not in seen:
        clean_imports.insert(0, "import pytest")
    return clean_imports, warnings


def _validate_fixtures(raw_fixtures: Any) -> Tuple[str, bool, List[str]]:
    if not isinstance(raw_fixtures, str) or not raw_fixtures.strip():
        return "", True, []
    code = raw_fixtures.strip()
    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        return code, False, [f"Fixtures syntax error at line {exc.lineno}: {exc.msg}"]
    _, warnings = _inspect_ast_safety_and_assertions(tree)
    return code, True, warnings


def _validate_candidate(
    raw_item: Any,
    index: int,
    seen_names: Set[str],
    default_target_file: str,
) -> ValidatedCandidateTest:
    if not isinstance(raw_item, dict):
        return ValidatedCandidateTest(
            name=f"test_invalid_entry_{index + 1}",
            category="edge_case",
            original_category="",
            target_file=default_target_file,
            target_symbol="",
            description="Invalid candidate object returned by provider.",
            assertions_summary="",
            confidence_note="",
            code="",
            syntax_valid=False,
            has_assertions=False,
            assertion_count=0,
            validation_issues=["Candidate entry was not a JSON object."],
            validation_status="INVALID",
        )

    raw_category = str(raw_item.get("category") or "").strip()
    category, category_known = normalize_category(raw_category)
    raw_name = str(raw_item.get("name") or f"test_candidate_{index + 1}").strip()
    target_file = str(raw_item.get("target_file") or default_target_file).strip()
    target_symbol = str(raw_item.get("target_symbol") or "").strip()
    description = str(raw_item.get("description") or "").strip()
    assertions_summary = str(raw_item.get("assertions_summary") or "").strip()
    confidence_note = str(raw_item.get("confidence_note") or "").strip()
    code = str(raw_item.get("code") or "").strip()

    issues: List[str] = []
    safety_warnings: List[str] = []
    if not category_known and raw_category:
        issues.append(f"Unknown category '{raw_category}' normalized to '{category}'.")

    if not code:
        issues.append("Candidate test code is empty.")
        return ValidatedCandidateTest(
            name=raw_name,
            category=category,
            original_category=raw_category,
            target_file=target_file,
            target_symbol=target_symbol,
            description=description,
            assertions_summary=assertions_summary,
            confidence_note=confidence_note,
            code=code,
            syntax_valid=False,
            has_assertions=False,
            assertion_count=0,
            validation_issues=issues,
            validation_status="INVALID",
        )

    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        issues.append(f"Python syntax error at line {exc.lineno}: {exc.msg}")
        return ValidatedCandidateTest(
            name=raw_name,
            category=category,
            original_category=raw_category,
            target_file=target_file,
            target_symbol=target_symbol,
            description=description,
            assertions_summary=assertions_summary,
            confidence_note=confidence_note,
            code=code,
            syntax_valid=False,
            has_assertions=False,
            assertion_count=0,
            validation_issues=issues,
            validation_status="INVALID",
        )

    test_fn_names = _extract_test_functions(tree)
    if not test_fn_names:
        issues.append("No top-level `test_*` function (or `Test*` class method) found in candidate code.")
        return ValidatedCandidateTest(
            name=raw_name,
            category=category,
            original_category=raw_category,
            target_file=target_file,
            target_symbol=target_symbol,
            description=description,
            assertions_summary=assertions_summary,
            confidence_note=confidence_note,
            code=code,
            syntax_valid=True,
            has_assertions=False,
            assertion_count=0,
            validation_issues=issues,
            validation_status="INVALID",
        )

    canonical_name = test_fn_names[0]
    assertion_count, safety_warnings = _inspect_ast_safety_and_assertions(tree)
    has_assertions = assertion_count > 0
    if not has_assertions:
        issues.append("No assertion detected (`assert`, `pytest.raises`, `pytest.warns`, or `assert*`).")

    if canonical_name in seen_names:
        issues.append(f"Duplicate test function name `{canonical_name}` detected in batch.")
    else:
        seen_names.add(canonical_name)

    if safety_warnings:
        issues.append("Contains static safety warning(s); inspect before execution.")

    status: ValidationStatus = "VALID_WITH_WARNINGS" if (issues or safety_warnings) else "VALID"
    return ValidatedCandidateTest(
        name=canonical_name,
        category=category,
        original_category=raw_category,
        target_file=target_file,
        target_symbol=target_symbol,
        description=description,
        assertions_summary=assertions_summary,
        confidence_note=confidence_note,
        code=code,
        syntax_valid=True,
        has_assertions=has_assertions,
        assertion_count=assertion_count,
        safety_warnings=safety_warnings,
        validation_issues=issues,
        validation_status=status,
        provenance=PROVENANCE_AI_GENERATED,
    )


def assemble_pytest_module(
    *,
    provider: str,
    model: str,
    source_version_number: int,
    imports: Sequence[str],
    fixtures: str,
    candidates: Sequence[Dict[str, Any]],
    fixtures_valid: bool = True,
    approved_only: bool = False,
) -> Tuple[str, bool, Optional[str]]:
    """Assemble a clean pytest module strictly from validated candidate dictionaries."""
    header = [
        '"""',
        "TestMind AI — Generated pytest candidate suite",
        f"Provenance: {PROVENANCE_AI_GENERATED} (UNEXECUTED — do not treat as confirmed defects)",
        f"Provider / Model: {provider} / {model}",
        f"Source Snapshot: v{source_version_number}",
        f"Subset: {'APPROVED tests only' if approved_only else 'All syntactically valid candidate tests'}",
        '"""',
        "",
    ]

    blocks: List[str] = ["\n".join(header)]
    import_lines = [line.strip() for line in imports if line.strip()]
    if "import pytest" not in import_lines:
        import_lines.insert(0, "import pytest")
    blocks.append("\n".join(import_lines) + "\n")

    if fixtures.strip() and fixtures_valid:
        blocks.append("# --- Shared Fixtures ---\n" + fixtures.strip() + "\n")

    included_count = 0
    seen_emitted: Set[str] = set()
    for item in candidates:
        if not item.get("syntax_valid"):
            continue
        if approved_only and item.get("approval_status") != "APPROVED":
            continue
        name = str(item.get("name") or "")
        code = str(item.get("code") or "").strip()
        if not code:
            continue
        if name in seen_emitted:
            blocks.append(f"# Skipped duplicate candidate: {name}\n")
            continue
        seen_emitted.add(name)
        category = str(item.get("category") or "edge_case")
        status = str(item.get("validation_status") or "VALID")
        blocks.append(f"# Category: {category} | Validation: {status} | Provenance: {PROVENANCE_AI_GENERATED}\n{code}\n")
        included_count += 1

    if included_count == 0:
        msg = (
            "No approved tests yet. Approve one or more valid candidates to build the approved suite."
            if approved_only
            else "No syntactically valid candidate tests were produced."
        )
        blocks.append(f"# {msg}\n")

    assembled = "\n".join(blocks).rstrip() + "\n"
    try:
        ast.parse(assembled)
        return assembled, True, None
    except SyntaxError as exc:
        return assembled, False, f"Assembled module syntax error at line {exc.lineno}: {exc.msg}"


def validate_and_assemble(
    *,
    raw_text: str,
    provider: str,
    model: str,
    source_version_number: int,
    default_target_file: str = "",
) -> ValidationReport:
    parsed, repair_applied, parse_error = parse_llm_json(raw_text)
    if parsed is None:
        assembled, assembled_ok, assembled_err = assemble_pytest_module(
            provider=provider,
            model=model,
            source_version_number=source_version_number,
            imports=["import pytest"],
            fixtures="",
            candidates=[],
            approved_only=False,
        )
        return ValidationReport(
            summary="",
            imports=["import pytest"],
            import_warnings=[],
            fixtures="",
            fixtures_valid=True,
            fixtures_warnings=[],
            candidates=[],
            assembled_code=assembled,
            assembled_syntax_valid=assembled_ok,
            assembled_syntax_error=assembled_err,
            parse_repair_applied=repair_applied,
            total_candidates=0,
            valid_count=0,
            warning_count=0,
            invalid_count=0,
            has_assertion_count=0,
            safety_warning_count=0,
            raw_parse_error=parse_error,
        )

    summary = str(parsed.get("summary") or "").strip()
    imports, import_warnings = _validate_imports(parsed.get("imports"))
    fixtures, fixtures_valid, fixtures_warnings = _validate_fixtures(parsed.get("fixtures"))

    raw_tests = parsed.get("tests")
    if not isinstance(raw_tests, list):
        raw_tests = []

    seen_names: Set[str] = set()
    candidates = [
        _validate_candidate(item, idx, seen_names, default_target_file)
        for idx, item in enumerate(raw_tests)
    ]

    assembled_inputs = [
        {
            "name": c.name,
            "category": c.category,
            "code": c.code,
            "syntax_valid": c.syntax_valid,
            "validation_status": c.validation_status,
            "approval_status": "PENDING",
        }
        for c in candidates
    ]
    assembled_code, assembled_ok, assembled_err = assemble_pytest_module(
        provider=provider,
        model=model,
        source_version_number=source_version_number,
        imports=imports,
        fixtures=fixtures,
        candidates=assembled_inputs,
        fixtures_valid=fixtures_valid,
        approved_only=False,
    )

    valid_count = sum(1 for c in candidates if c.validation_status == "VALID")
    warning_count = sum(1 for c in candidates if c.validation_status == "VALID_WITH_WARNINGS")
    invalid_count = sum(1 for c in candidates if c.validation_status == "INVALID")
    has_assertion_count = sum(1 for c in candidates if c.has_assertions)
    safety_warning_count = sum(len(c.safety_warnings) for c in candidates)

    return ValidationReport(
        summary=summary,
        imports=imports,
        import_warnings=import_warnings,
        fixtures=fixtures,
        fixtures_valid=fixtures_valid,
        fixtures_warnings=fixtures_warnings,
        candidates=candidates,
        assembled_code=assembled_code,
        assembled_syntax_valid=assembled_ok,
        assembled_syntax_error=assembled_err,
        parse_repair_applied=repair_applied,
        total_candidates=len(candidates),
        valid_count=valid_count,
        warning_count=warning_count,
        invalid_count=invalid_count,
        has_assertion_count=has_assertion_count,
        safety_warning_count=safety_warning_count,
    )
