"""Inventaire en lecture seule avec comptage des pages des PDF accessibles."""

import os
from collections import defaultdict
from datetime import UTC, datetime
from io import BytesIO
from pathlib import Path

from pypdf import PdfReader

from .file_preview import ChangedFile, LargeFile, read_inventory_file
from .safety import IGNORED, is_link

CATEGORIES = {
    "image": {".jpg", ".jpeg", ".png", ".gif", ".webp", ".svg", ".heic"},
    "document": {".pdf", ".doc", ".docx", ".txt", ".md", ".odt", ".rtf"},
    "presentation": {".ppt", ".pptx", ".odp"},
    "tableur": {".xls", ".xlsx", ".csv", ".ods"},
    "video": {".mp4", ".mkv", ".mov", ".avi", ".webm"},
    "audio": {".mp3", ".wav", ".flac", ".ogg"},
    "archive": {".zip", ".rar", ".7z", ".tar", ".gz"},
    "code": {".py", ".js", ".ts", ".html", ".css", ".java", ".c", ".cpp"},
    "temporaire": {".tmp", ".log", ".bak", ".swp", ".cache"},
}


def analyze(
    folder: Path,
    max_files=10000,
    *,
    checkpoint=None,
    max_entries=100000,
    metadata_only=False,
    previous=None,
):
    files, warnings = [], []
    cached = {
        item["path"]: item
        for item in (previous or {}).get("files", [])
        if item.get("pages") is not None
    }
    categories = defaultdict(lambda: {"count": 0, "size_bytes": 0})
    truncated = False
    entries = 0

    def visit():
        nonlocal entries
        entries += 1
        if checkpoint:
            checkpoint(len(files))
        return entries <= max_entries

    def on_error(error):
        if len(warnings) < 100:
            warnings.append(f"Dossier inaccessible : {error.filename}")

    for base, dirs, names in os.walk(folder, followlinks=False, onerror=on_error):
        if not visit():
            truncated = True
            break
        safe_dirs = []
        for name in sorted(dirs):
            if not visit():
                truncated = True
                break
            try:
                if (
                    name not in IGNORED
                    and not name.startswith(".")
                    and not is_link(Path(base) / name)
                ):
                    safe_dirs.append(name)
            except OSError as error:
                on_error(error)
        dirs[:] = safe_dirs
        if truncated:
            break
        for name in sorted(names):
            if not visit():
                truncated = True
                break
            if name.startswith("."):
                continue
            path = Path(base) / name
            try:
                if is_link(path) or not path.is_file():
                    continue
                if len(files) >= max_files:
                    truncated = True
                    break
                info = path.stat()
                extension = path.suffix.lower()
                category = next((k for k, v in CATEGORIES.items() if extension in v), "autre")
                files.append(
                    {
                        "path": path.relative_to(folder).as_posix(),
                        "name": name,
                        "extension": extension,
                        "size_bytes": info.st_size,
                        "category": category,
                        "modified_at": datetime.fromtimestamp(info.st_mtime, UTC).isoformat(),
                        "accessed_at": datetime.fromtimestamp(info.st_atime, UTC).isoformat(),
                    }
                )
                categories[category]["count"] += 1
                categories[category]["size_bytes"] += info.st_size
                if extension == ".pdf" and not metadata_only:
                    entry = files[-1]
                    old = cached.get(entry["path"])
                    if (
                        old
                        and old["modified_at"] == entry["modified_at"]
                        and old["size_bytes"] == entry["size_bytes"]
                    ):
                        entry["pages"] = old["pages"]
                        continue
                    try:
                        data = read_inventory_file(folder, entry)
                    except (ChangedFile, LargeFile, OSError, ValueError):
                        entry["pages"] = None
                    else:
                        try:
                            reader = PdfReader(BytesIO(data))
                            entry["pages"] = None if reader.is_encrypted else len(reader.pages)
                        except Exception:  # noqa: BLE001
                            # A malformed PDF must not interrupt the inventory.
                            entry["pages"] = None
            except OSError as error:
                on_error(error)
        if truncated:
            break
    return {
        "folder": str(folder),
        "total_files": len(files),
        "total_size_bytes": sum(f["size_bytes"] for f in files),
        "categories": dict(categories),
        "files": files,
        "warnings": warnings,
        "truncated": truncated,
    }
