from __future__ import annotations

import json
import os
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from .security import redact_sensitive


@contextmanager
def progress_lock(root: Path):
    """Serialize the sidebar and all MCP processes across each read/modify/write."""
    # Use a separate file because write_json replaces the data files by rename.
    with (root / ".progress.lock").open("a+b") as lock:
        if os.name == "nt":
            import msvcrt
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl
            fcntl.flock(lock, fcntl.LOCK_EX)
        # Closing the file releases the lock, including on exceptions.
        yield


def read_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    try:
        with path.open("r", encoding="utf-8-sig") as handle:
            return json.load(handle)
    except json.JSONDecodeError:
        return default


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8") as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    os.replace(tmp, path)


class ConversationStore:
    def __init__(self, data_dir: Path, limit_bytes: int, max_items: int) -> None:
        self.data_dir = data_dir
        self.dir = data_dir / "conversations"
        self.limit_bytes = limit_bytes
        self.max_items = max_items
        self.dir.mkdir(parents=True, exist_ok=True)

    def save(self, title: str, text: str, favorite: bool = False) -> Path:
        now_ms = int(time.time() * 1000)
        safe_title = "".join(ch if ch.isalnum() else "-" for ch in title).strip("-") or "conversation"
        path = self._allocate_path(now_ms, safe_title[:48])
        payload = {
            "title": title,
            "text": redact_sensitive(text),
            "favorite": favorite,
            "createdAt": now_ms,
        }
        write_json(path, payload)
        self.enforce_limits()
        return path

    def _allocate_path(self, now_ms: int, safe_title: str) -> Path:
        base = self.dir / f"{now_ms}-{safe_title}.json"
        if not base.exists():
            return base
        for suffix in range(2, 1000):
            candidate = self.dir / f"{now_ms}-{safe_title}-{suffix}.json"
            if not candidate.exists():
                return candidate
        raise RuntimeError("Could not allocate conversation cache file")

    def enforce_limits(self) -> None:
        files = sorted(self.dir.glob("*.json"), key=lambda item: item.stat().st_mtime)
        self._trim_by_count(files)
        self._trim_by_size()

    def _trim_by_count(self, files: list[Path]) -> None:
        while len(files) > self.max_items:
            candidate = self._oldest_non_favorite(files)
            if candidate is None:
                return
            candidate.unlink(missing_ok=True)
            files.remove(candidate)

    def _trim_by_size(self) -> None:
        files = sorted(self.dir.glob("*.json"), key=lambda item: item.stat().st_mtime)
        while self._total_size(files) > self.limit_bytes:
            candidate = self._oldest_non_favorite(files)
            if candidate is None:
                return
            candidate.unlink(missing_ok=True)
            files.remove(candidate)

    def _oldest_non_favorite(self, files: list[Path]) -> Path | None:
        for path in files:
            payload = read_json(path, {})
            if not payload.get("favorite", False):
                return path
        return None

    def _total_size(self, files: list[Path]) -> int:
        return sum(path.stat().st_size for path in files if path.exists())
