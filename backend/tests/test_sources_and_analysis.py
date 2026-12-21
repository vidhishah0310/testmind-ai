import io
import stat
import zipfile

from httpx import AsyncClient
import pytest

from app.analysis.ingestion import (
    IngestionLimits,
    ingest_pasted_source,
    ingest_zip_archive,
    validate_and_normalize_relpath,
)
from app.core.errors import AppError


async def _auth_headers(client: AsyncClient, email: str, name: str) -> dict[str, str]:
    res = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": name, "password": "Password123"},
    )
    assert res.status_code == 201
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


async def _create_project(client: AsyncClient, headers: dict[str, str], name: str = "Demo") -> str:
    res = await client.post("/api/v1/projects", headers=headers, json={"name": name})
    assert res.status_code == 201
    return res.json()["id"]


def _build_zip(entries: list[tuple[str, bytes, int | None]]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for name, content, mode in entries:
            info = zipfile.ZipInfo(name)
            info.compress_type = zipfile.ZIP_DEFLATED
            if mode is not None:
                info.external_attr = (mode & 0xFFFF) << 16
            zf.writestr(info, content)
    return buf.getvalue()


# --- Unit security tests for ingestion ---


@pytest.mark.parametrize(
    "bad_path",
    [
        "",
        "../secret.py",
        "pkg/../../secret.py",
        "/etc/passwd",
        "C:\\Windows\\system32\\evil.py",
        "foo\x00bar.py",
    ],
)
def test_validate_relpath_rejects_unsafe_paths(bad_path: str) -> None:
    with pytest.raises(AppError):
        validate_and_normalize_relpath(bad_path)


def test_zip_rejects_symlink_and_path_traversal() -> None:
    traversal_zip = _build_zip([("../../escape.py", b"x = 1\n", None)])
    with pytest.raises(AppError) as exc_trav:
        ingest_zip_archive(traversal_zip)
    assert exc_trav.value.code == "PATH_TRAVERSAL_DETECTED"

    symlink_zip = _build_zip([("link.py", b"target.py", stat.S_IFLNK | 0o777)])
    with pytest.raises(AppError) as exc_link:
        ingest_zip_archive(symlink_zip)
    assert exc_link.value.code == "UNSAFE_ARCHIVE_ENTRY"


def test_zip_rejects_bomb_compression_ratio() -> None:
    payload = b"a" * (200 * 1024)  # Compresses heavily (> 50:1)
    bomb_zip = _build_zip([("huge.py", payload, None)])
    with pytest.raises(AppError) as exc:
        ingest_zip_archive(bomb_zip, limits=IngestionLimits(max_compression_ratio=20.0))
    assert exc.value.code == "ZIP_BOMB_DETECTED"


def test_paste_rejects_binary_and_normalizes_crlf() -> None:
    with pytest.raises(AppError) as exc_bin:
        ingest_pasted_source("bad.py", "x = 1\x00\n")
    assert exc_bin.value.code == "BINARY_FILE_REJECTED"

    snap = ingest_pasted_source("app.py", "x = 1\r\ny = 2\r\n")
    assert snap.files[0].content == "x = 1\ny = 2\n"
    assert snap.files[0].line_count == 2


# --- API integration tests ---


@pytest.mark.asyncio
async def test_paste_source_ast_ruff_bandit_and_provenance(client: AsyncClient) -> None:
    headers = await _auth_headers(client, "alice@test.io", "Alice")
    pid = await _create_project(client, headers, "Security Sample")

    sample_code = """import os
import json

def dangerous(user_input: str, items: list = []) -> int:
    \"\"\"Deliberate lint, AST, and security issues for testing.\"\"\"
    try:
        result = eval(user_input)
        return int(result)
    except:
        return 0

class Calculator:
    def add(self, a: int, b: int) -> int:
        if a > 0 and b > 0:
            return a + b
        return a + b
"""
    res = await client.post(
        f"/api/v1/projects/{pid}/source/paste",
        headers=headers,
        json={"filename": "sample.py", "content": sample_code, "label": "Initial buggy", "auto_analyze": True},
    )
    assert res.status_code == 201
    body = res.json()
    version = body["source_version"]
    run = body["analysis_run"]

    assert version["version_number"] == 1
    assert version["ingestion_method"] == "paste"
    assert version["file_count"] == 1
    assert run is not None
    assert run["state"] == "COMPLETED"

    # Verify tool statuses honestly report real installed tools + Semgrep unavailable
    statuses = {t["tool"]: t for t in run["tool_statuses"]}
    assert statuses["ast"]["status"] == "completed"
    assert statuses["ruff"]["status"] == "completed"
    assert statuses["bandit"]["status"] == "completed"
    assert statuses["semgrep"]["status"] == "unavailable"

    # Verify symbols extracted accurately via AST
    sym_res = await client.get(f"/api/v1/runs/{run['id']}/symbols", headers=headers)
    assert sym_res.status_code == 200
    syms = sym_res.json()
    fn_names = {f["qualified_name"] for f in syms["functions"]}
    assert "dangerous" in fn_names
    assert "Calculator.add" in fn_names
    assert len(syms["classes"]) == 1
    assert syms["classes"][0]["name"] == "Calculator"
    add_fn = next(f for f in syms["functions"] if f["qualified_name"] == "Calculator.add")
    assert add_fn["cyclomatic_complexity"] == 3

    # Verify findings from AST, Ruff, and Bandit all carry STATIC_ANALYSIS provenance
    find_res = await client.get(f"/api/v1/runs/{run['id']}/findings?page_size=100", headers=headers)
    assert find_res.status_code == 200
    findings = find_res.json()["items"]
    assert len(findings) >= 4
    sources = {f["detection_source"] for f in findings}
    assert "ast" in sources
    assert "ruff" in sources
    assert "bandit" in sources
    assert all(f["provenance"] == "STATIC_ANALYSIS" for f in findings)

    # Filter by detection_source=bandit
    bandit_res = await client.get(
        f"/api/v1/runs/{run['id']}/findings?detection_source=bandit",
        headers=headers,
    )
    assert bandit_res.status_code == 200
    assert all(f["detection_source"] == "bandit" for f in bandit_res.json()["items"])
    assert any("B307" in f["rule_id"] for f in bandit_res.json()["items"])

    # Verify single file content fetch matches snapshot
    file_res = await client.get(
        f"/api/v1/projects/{pid}/versions/{version['id']}/file?path=sample.py",
        headers=headers,
    )
    assert file_res.status_code == 200
    assert "def dangerous" in file_res.json()["content"]


@pytest.mark.asyncio
async def test_multi_file_upload_zip_immutability_and_isolation(client: AsyncClient) -> None:
    alice = await _auth_headers(client, "owner@test.io", "Owner")
    bob = await _auth_headers(client, "other@test.io", "Other")
    pid = await _create_project(client, alice, "Multi File Pkg")

    # Upload 2 Python files with a local dependency (creates v1)
    up_res = await client.post(
        f"/api/v1/projects/{pid}/upload",
        headers=alice,
        files=[
            ("files", ("helpers.py", b"def double(x: int) -> int:\n    return x * 2\n", "text/x-python")),
            (
                "files",
                (
                    "app.py",
                    b"from helpers import double\n\ndef compute(n: int) -> int:\n    return double(n) + 1\n",
                    "text/x-python",
                ),
            ),
        ],
        data={"label": "Two files", "auto_analyze": "true"},
    )
    assert up_res.status_code == 201
    v1 = up_res.json()["source_version"]
    run1 = up_res.json()["analysis_run"]
    assert v1["version_number"] == 1
    assert run1["summary"]["local_dependency_count"] == 1

    # Upload valid ZIP archive (creates v2, skips README.md & __pycache__)
    good_zip = _build_zip(
        [
            ("pkg/__init__.py", b"", None),
            ("pkg/math_ops.py", b"def inc(x: int) -> int:\n    return x + 1\n", None),
            ("README.md", b"# readme\n", None),
            ("pkg/__pycache__/math_ops.cpython-311.pyc", b"\x00\x01", None),
        ]
    )
    zip_res = await client.post(
        f"/api/v1/projects/{pid}/upload",
        headers=alice,
        files=[("files", ("project.zip", good_zip, "application/zip"))],
        data={"label": "ZIP v2", "auto_analyze": "false"},
    )
    assert zip_res.status_code == 201
    v2 = zip_res.json()["source_version"]
    assert v2["version_number"] == 2
    assert v2["ingestion_method"] == "zip_upload"
    assert v2["file_count"] == 2
    assert "README.md" in v2["skipped_files"]
    assert zip_res.json()["analysis_run"] is None

    # Confirm v1 is preserved immutably alongside v2
    versions_res = await client.get(f"/api/v1/projects/{pid}/versions", headers=alice)
    assert versions_res.status_code == 200
    assert [v["version_number"] for v in versions_res.json()] == [2, 1]
    assert "content" not in versions_res.json()[0]["files"][0]

    # Malicious ZIP rejected
    bad_zip = _build_zip([("../evil.py", b"x = 1\n", None)])
    bad_res = await client.post(
        f"/api/v1/projects/{pid}/upload",
        headers=alice,
        files=[("files", ("evil.zip", bad_zip, "application/zip"))],
    )
    assert bad_res.status_code == 400
    assert bad_res.json()["error"]["code"] == "PATH_TRAVERSAL_DETECTED"

    # Manual re-analysis on v2 creates a new run
    re_res = await client.post(
        f"/api/v1/projects/{pid}/analyze",
        headers=alice,
        json={"source_version_id": v2["id"]},
    )
    assert re_res.status_code == 201
    run2 = re_res.json()
    assert run2["version_number"] == 2

    # Ownership isolation for Bob
    assert (await client.get(f"/api/v1/projects/{pid}/versions", headers=bob)).status_code == 404
    assert (await client.get(f"/api/v1/runs/{run1['id']}", headers=bob)).status_code == 404
    assert (await client.get(f"/api/v1/runs/{run1['id']}/findings", headers=bob)).status_code == 404
    assert (await client.get(f"/api/v1/runs/{run1['id']}/symbols", headers=bob)).status_code == 404

    # Deleting project cascades cleanly
    assert (await client.delete(f"/api/v1/projects/{pid}", headers=alice)).status_code == 204
    assert (await client.get(f"/api/v1/runs/{run1['id']}", headers=alice)).status_code == 404


@pytest.mark.asyncio
async def test_syntax_error_is_reported_gracefully(client: AsyncClient) -> None:
    headers = await _auth_headers(client, "syn@test.io", "Syn")
    pid = await _create_project(client, headers, "Broken Syntax")

    res = await client.post(
        f"/api/v1/projects/{pid}/source/paste",
        headers=headers,
        json={"filename": "broken.py", "content": "def broken(\n    return 1\n", "auto_analyze": True},
    )
    assert res.status_code == 201
    run = res.json()["analysis_run"]
    assert run["state"] == "COMPLETED"
    assert run["summary"]["syntax_error_count"] == 1

    find_res = await client.get(f"/api/v1/runs/{run['id']}/findings", headers=headers)
    items = find_res.json()["items"]
    assert any(f["rule_id"] == "SYNTAX_ERROR" and f["detection_source"] == "ast" for f in items)
