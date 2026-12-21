import hashlib
import io
import posixpath
import re
import stat
from dataclasses import dataclass
from typing import Dict, List, Set, Tuple
import zipfile

from fastapi import status

from app.analysis.base import SourceFileInput
from app.core.errors import AppError

_WINDOWS_DRIVE_RE = re.compile(r"^[a-zA-Z]:")
_ALLOWED_EXTENSIONS = {".py"}
_IGNORED_DIR_SEGMENTS = {"__pycache__", ".git", ".pytest_cache", ".ruff_cache", ".mypy_cache", "__MACOSX"}
_IGNORED_BASENAMES = {".ds_store", "thumbs.db"}
_IGNORED_EXTENSIONS = {".pyc", ".pyo", ".pyd"}


@dataclass(frozen=True)
class IngestionLimits:
    max_file_bytes: int = 1 * 1024 * 1024
    max_upload_bytes: int = 5 * 1024 * 1024
    max_uncompressed_bytes: int = 5 * 1024 * 1024
    max_files: int = 100
    max_compression_ratio: float = 50.0


@dataclass(frozen=True)
class IngestedSnapshot:
    files: List[SourceFileInput]
    skipped_files: List[str]
    total_bytes: int
    content_sha256: str


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def compute_snapshot_digest(files: List[SourceFileInput]) -> str:
    hasher = hashlib.sha256()
    for item in sorted(files, key=lambda f: f.path):
        hasher.update(f"{item.path}:{item.sha256}\n".encode("utf-8"))
    return hasher.hexdigest()


def validate_and_normalize_relpath(raw_path: str) -> str:
    if not raw_path or "\x00" in raw_path:
        raise AppError(
            code="INVALID_FILE_PATH",
            message="File path is empty or contains invalid null characters.",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    candidate = raw_path.strip().replace("\\", "/")
    if candidate.startswith("/") or _WINDOWS_DRIVE_RE.match(candidate):
        raise AppError(
            code="UNSAFE_FILE_PATH",
            message=f"Absolute paths are not allowed: '{raw_path}'.",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    raw_parts = candidate.split("/")
    if any(part == ".." for part in raw_parts):
        raise AppError(
            code="PATH_TRAVERSAL_DETECTED",
            message=f"Path traversal sequence rejected: '{raw_path}'.",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    normalized = posixpath.normpath(candidate).lstrip("./")
    if not normalized or normalized == "." or normalized.startswith("../") or normalized == "..":
        raise AppError(
            code="INVALID_FILE_PATH",
            message=f"Invalid normalized file path: '{raw_path}'.",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    if len(normalized) > 240:
        raise AppError(
            code="INVALID_FILE_PATH",
            message=f"File path is too long: '{normalized[:60]}...'.",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    return normalized


def _should_skip_zip_entry(normalized_path: str) -> bool:
    parts = normalized_path.split("/")
    if any(part in _IGNORED_DIR_SEGMENTS for part in parts):
        return True
    basename = parts[-1].lower()
    if basename in _IGNORED_BASENAMES:
        return True
    _, ext = posixpath.splitext(basename)
    if ext in _IGNORED_EXTENSIONS:
        return True
    return ext not in _ALLOWED_EXTENSIONS


def _decode_utf8_source(raw: bytes, path: str) -> str:
    if b"\x00" in raw:
        raise AppError(
            code="BINARY_FILE_REJECTED",
            message=f"Binary content detected in Python file '{path}'.",
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise AppError(
            code="INVALID_ENCODING",
            message=f"File '{path}' must be valid UTF-8 text.",
            status_code=status.HTTP_400_BAD_REQUEST,
        ) from exc


def _build_source_file(path: str, raw: bytes, limits: IngestionLimits) -> SourceFileInput:
    if len(raw) > limits.max_file_bytes:
        raise AppError(
            code="FILE_TOO_LARGE",
            message=f"File '{path}' exceeds the {limits.max_file_bytes} byte limit.",
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
        )
    text = _decode_utf8_source(raw, path)
    # Normalize CRLF/CR to LF for deterministic hashes and line numbering
    normalized_text = text.replace("\r\n", "\n").replace("\r", "\n")
    normalized_bytes = normalized_text.encode("utf-8")
    line_count = normalized_text.count("\n") + (1 if normalized_text and not normalized_text.endswith("\n") else 0)
    if normalized_text == "":
        line_count = 0
    return SourceFileInput(
        path=path,
        content=normalized_text,
        sha256=_sha256_bytes(normalized_bytes),
        size_bytes=len(normalized_bytes),
        line_count=line_count,
    )


def ingest_python_files(
    items: List[Tuple[str, bytes]],
    limits: IngestionLimits = IngestionLimits(),
) -> IngestedSnapshot:
    if not items:
        raise AppError(
            code="NO_FILES_PROVIDED",
            message="Upload at least one Python (.py) file.",
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    if len(items) > limits.max_files:
        raise AppError(
            code="TOO_MANY_FILES",
            message=f"Upload exceeds the maximum of {limits.max_files} files per snapshot.",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    files: List[SourceFileInput] = []
    seen_paths: Set[str] = set()
    total_bytes = 0

    for raw_name, raw_bytes in items:
        normalized = validate_and_normalize_relpath(raw_name)
        if not normalized.lower().endswith(".py"):
            raise AppError(
                code="UNSUPPORTED_FILE_TYPE",
                message=f"Only Python (.py) files are supported directly. Rejected: '{normalized}'.",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        if normalized in seen_paths:
            raise AppError(
                code="DUPLICATE_FILE_PATH",
                message=f"Duplicate file path in upload: '{normalized}'.",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        total_bytes += len(raw_bytes)
        if total_bytes > limits.max_uncompressed_bytes:
            raise AppError(
                code="UPLOAD_TOO_LARGE",
                message=f"Total upload size exceeds {limits.max_uncompressed_bytes} bytes.",
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            )
        seen_paths.add(normalized)
        files.append(_build_source_file(normalized, raw_bytes, limits))

    files.sort(key=lambda f: f.path)
    return IngestedSnapshot(
        files=files,
        skipped_files=[],
        total_bytes=sum(f.size_bytes for f in files),
        content_sha256=compute_snapshot_digest(files),
    )


def ingest_pasted_source(
    filename: str,
    content: str,
    limits: IngestionLimits = IngestionLimits(),
) -> IngestedSnapshot:
    normalized = validate_and_normalize_relpath(filename)
    if not normalized.lower().endswith(".py"):
        raise AppError(
            code="UNSUPPORTED_FILE_TYPE",
            message="Pasted filename must end with '.py'.",
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    if not content.strip():
        raise AppError(
            code="EMPTY_SOURCE_CODE",
            message="Source code cannot be empty.",
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    raw = content.encode("utf-8")
    return ingest_python_files([(normalized, raw)], limits=limits)


def ingest_zip_archive(
    archive_bytes: bytes,
    limits: IngestionLimits = IngestionLimits(),
) -> IngestedSnapshot:
    if len(archive_bytes) > limits.max_upload_bytes:
        raise AppError(
            code="UPLOAD_TOO_LARGE",
            message=f"ZIP archive exceeds the {limits.max_upload_bytes} byte upload limit.",
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
        )
    if not zipfile.is_zipfile(io.BytesIO(archive_bytes)):
        raise AppError(
            code="INVALID_ZIP_ARCHIVE",
            message="Uploaded file is not a valid ZIP archive.",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    files: List[SourceFileInput] = []
    skipped_files: List[str] = []
    seen_paths: Set[str] = set()
    total_uncompressed = 0

    try:
        with zipfile.ZipFile(io.BytesIO(archive_bytes), mode="r") as zf:
            infos = zf.infolist()
            if len(infos) > limits.max_files * 5:
                raise AppError(
                    code="ZIP_TOO_MANY_ENTRIES",
                    message="ZIP archive contains too many entries.",
                    status_code=status.HTTP_400_BAD_REQUEST,
                )

            for info in infos:
                # Reject symlinks strictly using Unix mode bits stored in external_attr
                mode = (info.external_attr >> 16) & 0o170000
                if stat.S_ISLNK(mode):
                    raise AppError(
                        code="UNSAFE_ARCHIVE_ENTRY",
                        message=f"Symlink entry rejected in ZIP archive: '{info.filename}'.",
                        status_code=status.HTTP_400_BAD_REQUEST,
                    )

                if info.is_dir():
                    # Still validate directory names for path traversal / absolute paths
                    raw_dir = info.filename.rstrip("/\\")
                    if raw_dir:
                        validate_and_normalize_relpath(raw_dir)
                    continue

                if info.flag_bits & 0x1:
                    raise AppError(
                        code="ENCRYPTED_ARCHIVE_REJECTED",
                        message=f"Encrypted ZIP entry is not supported: '{info.filename}'.",
                        status_code=status.HTTP_400_BAD_REQUEST,
                    )

                normalized = validate_and_normalize_relpath(info.filename)

                # Zip-bomb checks even before reading
                if info.file_size > limits.max_file_bytes and not _should_skip_zip_entry(normalized):
                    raise AppError(
                        code="FILE_TOO_LARGE",
                        message=f"ZIP entry '{normalized}' exceeds the {limits.max_file_bytes} byte limit.",
                        status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                    )
                if info.compress_size > 0:
                    ratio = info.file_size / info.compress_size
                    if ratio > limits.max_compression_ratio and info.file_size > 64 * 1024:
                        raise AppError(
                            code="ZIP_BOMB_DETECTED",
                            message=f"Suspicious compression ratio detected for '{normalized}'.",
                            status_code=status.HTTP_400_BAD_REQUEST,
                        )
                elif info.file_size > 64 * 1024:
                    raise AppError(
                        code="ZIP_BOMB_DETECTED",
                        message=f"Suspicious archive entry size detected for '{normalized}'.",
                        status_code=status.HTTP_400_BAD_REQUEST,
                    )

                if _should_skip_zip_entry(normalized):
                    skipped_files.append(normalized)
                    continue

                if len(files) >= limits.max_files:
                    raise AppError(
                        code="TOO_MANY_FILES",
                        message=f"ZIP archive contains more than {limits.max_files} Python files.",
                        status_code=status.HTTP_400_BAD_REQUEST,
                    )
                if normalized in seen_paths:
                    raise AppError(
                        code="DUPLICATE_FILE_PATH",
                        message=f"Duplicate Python file path in ZIP archive: '{normalized}'.",
                        status_code=status.HTTP_400_BAD_REQUEST,
                    )

                # Stream read with hard byte cap (prevents spoofed info.file_size headers)
                with zf.open(info, mode="r") as entry_stream:
                    raw = entry_stream.read(limits.max_file_bytes + 1)
                if len(raw) > limits.max_file_bytes:
                    raise AppError(
                        code="FILE_TOO_LARGE",
                        message=f"ZIP entry '{normalized}' exceeds the {limits.max_file_bytes} byte limit.",
                        status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                    )
                total_uncompressed += len(raw)
                if total_uncompressed > limits.max_uncompressed_bytes:
                    raise AppError(
                        code="UPLOAD_TOO_LARGE",
                        message=f"Extracted Python files exceed {limits.max_uncompressed_bytes} bytes.",
                        status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                    )

                seen_paths.add(normalized)
                files.append(_build_source_file(normalized, raw, limits))
    except zipfile.BadZipFile as exc:
        raise AppError(
            code="INVALID_ZIP_ARCHIVE",
            message="ZIP archive is corrupted or unreadable.",
            status_code=status.HTTP_400_BAD_REQUEST,
        ) from exc

    if not files:
        raise AppError(
            code="NO_PYTHON_FILES",
            message="ZIP archive contained no valid Python (.py) files.",
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    files.sort(key=lambda f: f.path)
    return IngestedSnapshot(
        files=files,
        skipped_files=sorted(skipped_files)[:100],
        total_bytes=sum(f.size_bytes for f in files),
        content_sha256=compute_snapshot_digest(files),
    )


def build_module_lookup(files: List[SourceFileInput]) -> Dict[str, str]:
    """Map dotted module names (e.g. pkg.utils, utils) to normalized relative file paths."""
    lookup: Dict[str, str] = {}
    for f in files:
        no_ext = f.path[:-3] if f.path.endswith(".py") else f.path
        dotted = no_ext.replace("/", ".")
        lookup[dotted] = f.path
        if dotted.endswith(".__init__"):
            pkg = dotted[: -len(".__init__")]
            if pkg:
                lookup[pkg] = f.path
    return lookup
