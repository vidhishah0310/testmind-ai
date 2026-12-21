import importlib.metadata
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
from typing import Dict, List, Optional, Tuple

from app.analysis.base import SeverityLevel, SourceFileInput, StaticFindingRecord, ToolRunStatus


def _sanitized_env(base_dir: Path) -> Dict[str, str]:
    """Pass only minimal OS runtime vars to subprocess analyzers (never app secrets)."""
    allowed = {"PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "LANG", "LC_ALL"}
    env = {k: v for k, v in os.environ.items() if k.upper() in allowed}
    isolated_home = str(base_dir)
    env["HOME"] = isolated_home
    env["USERPROFILE"] = isolated_home
    env["LOCALAPPDATA"] = isolated_home
    env["PYTHONUTF8"] = "1"
    env["NO_COLOR"] = "1"
    env["PYTHONNOUSERSITE"] = "1"
    return env


def _package_version(dist_name: str) -> Optional[str]:
    try:
        return importlib.metadata.version(dist_name)
    except importlib.metadata.PackageNotFoundError:
        return None


def _normalize_relative_path(raw_path: str, base_dir: Path) -> str:
    try:
        resolved = Path(raw_path).resolve()
        rel = resolved.relative_to(base_dir.resolve())
        return rel.as_posix()
    except Exception:
        return Path(raw_path).name


def _line_snippet(file_map: Dict[str, List[str]], rel_path: str, line: int) -> str:
    lines = file_map.get(rel_path)
    if not lines:
        return ""
    if 1 <= line <= len(lines):
        return lines[line - 1].strip()[:300]
    return ""


def _materialize_snapshot(files: List[SourceFileInput], base_dir: Path) -> None:
    resolved_base = base_dir.resolve()
    for item in files:
        target = (resolved_base / item.path).resolve()
        target.relative_to(resolved_base)  # Final defense-in-depth containment check
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(item.content, encoding="utf-8")


def _map_ruff_severity(code: str) -> SeverityLevel:
    if code in {"E999", "F821", "F822", "F823", "F831"} or code.startswith("S"):
        return "HIGH"
    if code.startswith(("F", "E", "B")):
        return "MEDIUM"
    return "LOW"


def _map_bandit_severity(raw: str) -> SeverityLevel:
    upper = raw.upper()
    if upper == "HIGH":
        return "HIGH"
    if upper == "MEDIUM":
        return "MEDIUM"
    return "LOW"


def _run_ruff(
    base_dir: Path,
    file_map: Dict[str, List[str]],
    timeout_seconds: int,
) -> Tuple[List[StaticFindingRecord], ToolRunStatus]:
    version = _package_version("ruff")
    if version is None:
        return [], ToolRunStatus(
            tool="ruff",
            status="unavailable",
            version=None,
            duration_ms=0.0,
            finding_count=0,
            message="Ruff is not installed in the Python environment.",
        )

    started = time.perf_counter()
    try:
        proc = subprocess.run(
            [sys.executable, "-m", "ruff", "check", "--output-format", "json", "--no-cache", str(base_dir)],
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            env=_sanitized_env(base_dir),
            cwd=str(base_dir),
            shell=False,
        )
        duration_ms = round((time.perf_counter() - started) * 1000, 2)
    except subprocess.TimeoutExpired:
        return [], ToolRunStatus(
            tool="ruff",
            status="timed_out",
            version=version,
            duration_ms=round((time.perf_counter() - started) * 1000, 2),
            finding_count=0,
            message=f"Ruff timed out after {timeout_seconds}s.",
        )
    except Exception as exc:
        return [], ToolRunStatus(
            tool="ruff",
            status="failed",
            version=version,
            duration_ms=round((time.perf_counter() - started) * 1000, 2),
            finding_count=0,
            message=f"Ruff failed to execute: {exc}",
        )

    # Ruff exits 0 (no findings), 1 (findings found), 2 (execution error)
    if proc.returncode not in (0, 1):
        return [], ToolRunStatus(
            tool="ruff",
            status="failed",
            version=version,
            duration_ms=duration_ms,
            finding_count=0,
            message=(proc.stderr.strip() or f"Ruff exited with code {proc.returncode}.")[:300],
        )

    raw_output = proc.stdout.strip()
    if not raw_output:
        return [], ToolRunStatus(
            tool="ruff",
            status="completed",
            version=version,
            duration_ms=duration_ms,
            finding_count=0,
        )

    try:
        items = json.loads(raw_output)
    except json.JSONDecodeError as exc:
        return [], ToolRunStatus(
            tool="ruff",
            status="failed",
            version=version,
            duration_ms=duration_ms,
            finding_count=0,
            message=f"Failed to parse Ruff JSON output: {exc}",
        )

    findings: List[StaticFindingRecord] = []
    for entry in items:
        rule_id = str(entry.get("code") or "RUFF_ISSUE")
        rel_path = _normalize_relative_path(str(entry.get("filename", "")), base_dir)
        loc = entry.get("location") or {}
        end_loc = entry.get("end_location") or {}
        line = int(loc.get("row") or 1)
        col = int(loc.get("column") or 1)
        end_line = int(end_loc.get("row") or line)
        fix_obj = entry.get("fix")
        remediation = ""
        if isinstance(fix_obj, dict) and fix_obj.get("message"):
            remediation = str(fix_obj["message"])
        elif entry.get("url"):
            remediation = f"See rule documentation: {entry['url']}"

        findings.append(
            StaticFindingRecord(
                finding_id=f"ruff:{rule_id}:{rel_path}:{line}:{col}",
                file_path=rel_path,
                line=line,
                column=col,
                end_line=end_line,
                severity=_map_ruff_severity(rule_id),
                raw_severity=rule_id,
                detection_source="ruff",
                rule_id=rule_id,
                description=str(entry.get("message") or "Ruff finding."),
                evidence=_line_snippet(file_map, rel_path, line),
                suggested_remediation=remediation,
            )
        )

    return findings, ToolRunStatus(
        tool="ruff",
        status="completed",
        version=version,
        duration_ms=duration_ms,
        finding_count=len(findings),
    )


def _run_bandit(
    base_dir: Path,
    file_map: Dict[str, List[str]],
    timeout_seconds: int,
) -> Tuple[List[StaticFindingRecord], ToolRunStatus]:
    version = _package_version("bandit")
    if version is None:
        return [], ToolRunStatus(
            tool="bandit",
            status="unavailable",
            version=None,
            duration_ms=0.0,
            finding_count=0,
            message="Bandit is not installed in the Python environment.",
        )

    started = time.perf_counter()
    try:
        proc = subprocess.run(
            [sys.executable, "-m", "bandit", "-r", str(base_dir), "-f", "json", "-q"],
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            env=_sanitized_env(base_dir),
            cwd=str(base_dir),
            shell=False,
        )
        duration_ms = round((time.perf_counter() - started) * 1000, 2)
    except subprocess.TimeoutExpired:
        return [], ToolRunStatus(
            tool="bandit",
            status="timed_out",
            version=version,
            duration_ms=round((time.perf_counter() - started) * 1000, 2),
            finding_count=0,
            message=f"Bandit timed out after {timeout_seconds}s.",
        )
    except Exception as exc:
        return [], ToolRunStatus(
            tool="bandit",
            status="failed",
            version=version,
            duration_ms=round((time.perf_counter() - started) * 1000, 2),
            finding_count=0,
            message=f"Bandit failed to execute: {exc}",
        )

    if proc.returncode not in (0, 1):
        return [], ToolRunStatus(
            tool="bandit",
            status="failed",
            version=version,
            duration_ms=duration_ms,
            finding_count=0,
            message=(proc.stderr.strip() or f"Bandit exited with code {proc.returncode}.")[:300],
        )

    raw_output = proc.stdout.strip()
    if not raw_output:
        return [], ToolRunStatus(
            tool="bandit",
            status="completed",
            version=version,
            duration_ms=duration_ms,
            finding_count=0,
        )

    try:
        parsed = json.loads(raw_output)
    except json.JSONDecodeError as exc:
        return [], ToolRunStatus(
            tool="bandit",
            status="failed",
            version=version,
            duration_ms=duration_ms,
            finding_count=0,
            message=f"Failed to parse Bandit JSON output: {exc}",
        )

    findings: List[StaticFindingRecord] = []
    for entry in parsed.get("results") or []:
        rule_id = str(entry.get("test_id") or "BANDIT_ISSUE")
        rel_path = _normalize_relative_path(str(entry.get("filename", "")), base_dir)
        line = int(entry.get("line_number") or 1)
        col = int(entry.get("col_offset") or 0) + 1
        line_range = entry.get("line_range") or [line]
        end_line = int(max(line_range)) if line_range else line
        raw_sev = str(entry.get("issue_severity") or "LOW")
        confidence = str(entry.get("issue_confidence") or "UNDEFINED")
        cwe = entry.get("issue_cwe") or {}
        cwe_text = f" (CWE-{cwe['id']})" if isinstance(cwe, dict) and cwe.get("id") else ""
        more_info = str(entry.get("more_info") or "")
        remediation = f"Review security rule {rule_id}{cwe_text}."
        if more_info:
            remediation += f" Reference: {more_info}"

        evidence = str(entry.get("code") or "").strip()[:300] or _line_snippet(file_map, rel_path, line)
        findings.append(
            StaticFindingRecord(
                finding_id=f"bandit:{rule_id}:{rel_path}:{line}:{col}",
                file_path=rel_path,
                line=line,
                column=col,
                end_line=end_line,
                severity=_map_bandit_severity(raw_sev),
                raw_severity=f"{raw_sev} (confidence: {confidence})",
                detection_source="bandit",
                rule_id=rule_id,
                description=f"{entry.get('issue_text', 'Bandit security finding.')}{cwe_text}",
                evidence=evidence,
                suggested_remediation=remediation,
            )
        )

    return findings, ToolRunStatus(
        tool="bandit",
        status="completed",
        version=version,
        duration_ms=duration_ms,
        finding_count=len(findings),
    )


def _check_semgrep() -> ToolRunStatus:
    """Semgrep is optional; report availability honestly without faking execution."""
    if shutil.which("semgrep") is None:
        return ToolRunStatus(
            tool="semgrep",
            status="unavailable",
            version=None,
            duration_ms=0.0,
            finding_count=0,
            message="Semgrep is optional and not installed in this environment.",
        )
    return ToolRunStatus(
        tool="semgrep",
        status="unavailable",
        version=None,
        duration_ms=0.0,
        finding_count=0,
        message="Semgrep binary detected, but offline rule packs are not configured yet.",
    )


def run_static_analysis_tools(
    files: List[SourceFileInput],
    timeout_seconds: int = 30,
) -> Tuple[List[StaticFindingRecord], List[ToolRunStatus]]:
    """Run Ruff, Bandit, and optional Semgrep check against an isolated temp snapshot."""
    file_map = {f.path: f.content.split("\n") for f in files}
    findings: List[StaticFindingRecord] = []
    statuses: List[ToolRunStatus] = []

    with tempfile.TemporaryDirectory(prefix="testmind_sa_") as tmp:
        base_dir = Path(tmp)
        _materialize_snapshot(files, base_dir)

        ruff_findings, ruff_status = _run_ruff(base_dir, file_map, timeout_seconds)
        findings.extend(ruff_findings)
        statuses.append(ruff_status)

        bandit_findings, bandit_status = _run_bandit(base_dir, file_map, timeout_seconds)
        findings.extend(bandit_findings)
        statuses.append(bandit_status)

    statuses.append(_check_semgrep())
    return findings, statuses
