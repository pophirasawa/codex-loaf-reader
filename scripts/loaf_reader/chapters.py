from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Chapter:
    title: str
    text: str
    index: int


CHAPTER_PATTERNS = [
    re.compile(r"^\s*第\s*[0-9零〇一二三四五六七八九十百千万两]+\s*[章节回卷部集].*$"),
    re.compile(r"^\s*Chapter\s+\d+.*$", re.IGNORECASE),
    re.compile(r"^\s*卷\s*[0-9零〇一二三四五六七八九十百千万两]+.*$"),
    re.compile(r"^\s{0,3}#{1,6}\s+.+$"),
]


def detect_encoding(raw: bytes) -> str:
    if raw.startswith(b"\xef\xbb\xbf"):
        return "utf-8-sig"
    if raw.startswith(b"\xff\xfe"):
        return "utf-16-le"
    if raw.startswith(b"\xfe\xff"):
        return "utf-16-be"
    for encoding in ("utf-8", "gbk", "gb18030", "utf-16"):
        try:
            raw.decode(encoding)
            return encoding
        except UnicodeDecodeError:
            continue
    return "utf-8"


def decode_bytes(raw: bytes, preferred: str | None = None) -> str:
    encodings = []
    if preferred:
        encodings.append(preferred)
    encodings.append(detect_encoding(raw))
    encodings.extend(["utf-8-sig", "utf-8", "gbk", "gb18030", "utf-16"])
    seen: set[str] = set()
    for encoding in encodings:
        if encoding in seen:
            continue
        seen.add(encoding)
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def split_chapters(text: str, chunk_size: int = 6000) -> list[Chapter]:
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = normalized.split("\n")
    headings: list[tuple[int, str]] = []
    for index, line in enumerate(lines):
        stripped = line.strip()
        if stripped and any(pattern.match(stripped) for pattern in CHAPTER_PATTERNS):
            headings.append((index, _clean_title(stripped)))
    if not headings:
        return _chunk_text(normalized, chunk_size)

    chapters: list[Chapter] = []
    for idx, (line_index, title) in enumerate(headings):
        next_line = headings[idx + 1][0] if idx + 1 < len(headings) else len(lines)
        body = "\n".join(lines[line_index + 1 : next_line]).strip()
        chapters.append(Chapter(title=title, text=body, index=idx))
    return chapters


def _clean_title(line: str) -> str:
    return re.sub(r"^#{1,6}\s+", "", line).strip()


def _chunk_text(text: str, chunk_size: int) -> list[Chapter]:
    if text == "":
        return [Chapter(title="片段 1", text="", index=0)]
    chapters = []
    for index, start in enumerate(range(0, len(text), chunk_size)):
        chunk = text[start : start + chunk_size]
        chapters.append(Chapter(title=f"片段 {index + 1}", text=chunk, index=index))
    return chapters
