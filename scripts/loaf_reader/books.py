from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

from .formats import SUPPORTED_EXTENSIONS, load_book_file


def default_library_path(data_dir: Path) -> Path:
    return data_dir / "books"


def resolve_library_path(config: dict[str, Any], data_dir: Path) -> Path:
    configured = str(config.get("bookLibraryPath") or "").strip()
    if configured:
        return Path(configured).expanduser()
    return default_library_path(data_dir)


def scan_library(path: Path) -> dict[str, list[dict[str, Any]]]:
    path.mkdir(parents=True, exist_ok=True)
    books = []
    for file_path in sorted(path.rglob("*"), key=lambda item: str(item).lower()):
        if not file_path.is_file() or file_path.suffix.lower() not in SUPPORTED_EXTENSIONS:
            continue
        try:
            chapters = load_book_file(file_path)
        except Exception:
            continue
        books.append({
            "id": book_id_for_path(file_path),
            "title": file_path.stem,
            "path": str(file_path),
            "format": file_path.suffix.lower(),
            "chapterCount": len(chapters),
            "chapters": [
                {
                    "index": chapter.index,
                    "title": chapter.title,
                    "length": len(chapter.text),
                }
                for chapter in chapters
            ],
        })
    return {"books": books}


def book_id_for_path(path: Path) -> str:
    normalized = str(path.resolve()).lower()
    digest = hashlib.sha1(normalized.encode("utf-8")).hexdigest()[:12]
    return f"{path.stem}-{digest}"
