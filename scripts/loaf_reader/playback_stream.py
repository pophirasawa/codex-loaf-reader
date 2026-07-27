from __future__ import annotations

import re
import random
from dataclasses import replace
from pathlib import Path
from typing import Any

from .chapters import Chapter
from .config import DEFAULT_STREAM_POLICY
from .formats import load_book_file
from .player import MODEL_PROFILES, PlayerState


BOOK_CHUNK_TARGET_CHARS = 200
MAX_RANDOM_SOURCE_STREAK = 3


def build_next_playback_item(
    state: PlayerState,
    book_index: dict[str, Any],
    fake_items: list[dict[str, str]],
    stream_index: int = 0,
    mix_seed: str | int = "default",
    mix_ratios: dict[str, Any] | None = None,
) -> tuple[dict[str, str] | None, PlayerState | None]:
    book_item, next_book_state = _next_book_item_for_state(state, book_index)
    fake_item = _fake_item_at(fake_items, stream_index)

    if state.mode == "reading":
        if book_item:
            return book_item, next_book_state
        return fake_item, None
    if state.mode == "disguise":
        return fake_item, None

    if _mixed_source_at(
        state.model_profile,
        stream_index,
        mix_seed=mix_seed,
        mix_ratios=mix_ratios,
    ) == "book" and book_item:
        return book_item, next_book_state
    if fake_item:
        return fake_item, None
    if book_item:
        return book_item, next_book_state
    return None, None


def _next_book_item_for_state(
    state: PlayerState,
    book_index: dict[str, Any],
) -> tuple[dict[str, str] | None, PlayerState | None]:
    cursor = _book_cursor_for_state(state, book_index)
    if not cursor:
        return None, None
    chapter, chapter_index, start, chunks = cursor
    item = {
        "source": "book",
        "title": chapter.title,
        "text": chunks[start],
    }
    next_state = replace(state, chapter_index=chapter_index, paragraph_index=start + 1)
    return item, next_state


def _book_cursor_for_state(
    state: PlayerState,
    book_index: dict[str, Any],
) -> tuple[Chapter, int, int, list[str]] | None:
    if not state.book_id:
        return None
    book = _find_book(book_index, state.book_id)
    if not book:
        return None
    path = Path(str(book.get("path") or ""))
    if not path.exists():
        return None
    try:
        chapters = load_book_file(path)
    except Exception:
        return None
    if not chapters:
        return None

    first_chapter = min(max(state.chapter_index, 0), len(chapters) - 1)
    for chapter_index in range(first_chapter, len(chapters)):
        chapter = chapters[chapter_index]
        chunks = _chapter_chunks(chapter.text)
        start = max(state.paragraph_index, 0) if chapter_index == first_chapter else 0
        if start < len(chunks):
            return chapter, chapter_index, start, chunks
    return None


def _find_book(book_index: dict[str, Any], book_id: str) -> dict[str, Any] | None:
    for book in book_index.get("books", []):
        if book.get("id") == book_id:
            return book
    return None


def _fake_item_at(fake_items: list[dict[str, str]], stream_index: int) -> dict[str, str] | None:
    if not fake_items:
        return None
    item = fake_items[stream_index % len(fake_items)]
    return {
        "source": str(item.get("source") or "work"),
        "title": str(item.get("title") or "Codex"),
        "text": str(item.get("text") or "").strip(),
    }


def _mixed_source_at(
    profile: str,
    stream_index: int,
    mix_seed: str | int = "default",
    mix_ratios: dict[str, Any] | None = None,
) -> str:
    if mix_ratios:
        ratio = mix_ratios.get(profile) or mix_ratios.get("balanced") or {}
        fake_count = int(ratio.get("fake", 0))
        book_count = int(ratio.get("book", 0))
    else:
        ratio = DEFAULT_STREAM_POLICY["modelMixRatios"].get(
            profile,
            DEFAULT_STREAM_POLICY["modelMixRatios"]["balanced"],
        )
        fake_count = int(ratio["fake"])
        book_count = int(ratio["book"])
    total = book_count + fake_count
    if total <= 0 or book_count <= 0:
        return "work"
    if fake_count <= 0:
        return "book"

    book_probability = book_count / total
    rng = random.Random(f"{mix_seed}:{profile}")
    streak_source = ""
    streak_length = 0
    selected = "work"
    for _ in range(max(0, stream_index) + 1):
        if streak_length >= MAX_RANDOM_SOURCE_STREAK:
            selected = "work" if streak_source == "book" else "book"
        else:
            selected = "book" if rng.random() < book_probability else "work"
        if selected == streak_source:
            streak_length += 1
        else:
            streak_source = selected
            streak_length = 1
    return selected


def _chapter_chunks(text: str, target_chars: int = BOOK_CHUNK_TARGET_CHARS) -> list[str]:
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    blocks = [_clean_book_block(part) for part in re.split(r"\n\s*\n+", normalized) if part.strip()]
    if not blocks:
        return []

    chunks: list[str] = []
    current = ""
    for block in blocks:
        pieces = _split_paragraph(block, target_chars)
        for index, piece in enumerate(pieces):
            if index > 0 and current:
                chunks.append(current)
                current = ""
            separator = "\n\n" if current else ""
            if current and len(current) + len(separator) + len(piece) > target_chars:
                chunks.append(current)
                current = piece
                continue
            current = piece if not current else f"{current}{separator}{piece}"
    if current:
        chunks.append(current)
    return chunks


def _split_paragraph(paragraph: str, target_chars: int) -> list[str]:
    text = _clean_book_block(paragraph)
    if not text:
        return []
    if len(text) <= target_chars:
        return [text]

    chunks: list[str] = []
    current = ""
    for unit in _sentence_units(text):
        if len(unit) > target_chars:
            if current:
                chunks.append(current)
                current = ""
            chunks.extend(_hard_split(unit, target_chars))
            continue
        if current and len(current) + len(unit) > target_chars:
            chunks.append(current)
            current = unit
        else:
            current += unit
    if current:
        chunks.append(current)
    return chunks


def _sentence_units(text: str) -> list[str]:
    endings = set(".!?;," + "\u3002\uff01\uff1f\uff1b\uff0c")
    units: list[str] = []
    start = 0
    for index, char in enumerate(text):
        if char in endings:
            units.append(text[start:index + 1])
            start = index + 1
    if start < len(text):
        units.append(text[start:])
    return [unit for unit in units if unit]


def _hard_split(text: str, target_chars: int) -> list[str]:
    return [text[index:index + target_chars] for index in range(0, len(text), target_chars)]


def _clean_book_block(text: str) -> str:
    lines = []
    for line in str(text).split("\n"):
        stripped = re.sub(r"[ \t\f\v]+", " ", line.strip())
        if stripped:
            lines.append(stripped)
    return "\n".join(lines)
