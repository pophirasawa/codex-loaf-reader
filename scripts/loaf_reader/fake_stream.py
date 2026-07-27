from __future__ import annotations

import random
from typing import Any

from .default_stream import FORMULA_NOTES, FOLLOW_UP_NOTES, IMPLEMENTATION_NOTES, REVIEW_NOTES, WORK_TOPICS


FAKE_ITEM_MIN_CHARS = 180
FAKE_ITEM_MAX_CHARS = 420


def _compact_section(text: str, limit: int) -> str:
    cleaned = " ".join(str(text).split())
    if len(cleaned) <= limit:
        return cleaned
    return f"{cleaned[:limit].rstrip()}..."


def _split_stream_segments(text: str) -> list[str]:
    normalized = str(text).replace("\r\n", "\n").replace("\r", "\n")
    return [line.strip() for line in normalized.split("\n") if line.strip()]


def build_fake_pool(pool_size: int = 200, seed: int | str | None = None) -> list[dict[str, str]]:
    rng = random.Random(seed)
    items: list[dict[str, str]] = []
    for index in range(pool_size):
        title, body = rng.choice(WORK_TOPICS)
        formula = rng.choice(FORMULA_NOTES)
        note = rng.choice(IMPLEMENTATION_NOTES + REVIEW_NOTES)
        follow_up = rng.choice(FOLLOW_UP_NOTES)
        title_suffix = rng.choice(["检查", "整理", "验证", "收敛", "复核", "记录"])
        detail_parts = [
            _compact_section(body, 130),
            _compact_section(formula, 120),
            _compact_section(note, 110),
            _compact_section(follow_up, 90),
        ]
        while len(" ".join(detail_parts)) < FAKE_ITEM_MIN_CHARS:
            detail_parts.append(_compact_section(rng.choice(IMPLEMENTATION_NOTES + REVIEW_NOTES + FOLLOW_UP_NOTES), 100))
        detail = _compact_section(" ".join(detail_parts), FAKE_ITEM_MAX_CHARS)
        items.append({
            "source": "work",
            "title": f"{title}{title_suffix} {index + 1:03d}",
            "text": detail,
        })
    return items


def sample_fake_items(
    pool: list[dict[str, Any]],
    count: int = 50,
    seed: int | str | None = None,
) -> list[dict[str, str]]:
    rng = random.Random(seed)
    normalized = [
        {
            "source": "work",
            "title": str(item.get("title") or "进度记录"),
            "text": str(item.get("text") or "").strip(),
        }
        for item in pool
        if str(item.get("text") or "").strip()
    ]
    expanded: list[dict[str, str]] = []
    for item in normalized:
        segments = _split_stream_segments(item["text"])
        for index, segment in enumerate(segments):
            expanded.append({
                "source": item["source"],
                "title": item["title"] if len(segments) == 1 else f"{item['title']} · {index + 1}",
                "text": segment,
            })
    normalized = expanded
    if len(normalized) <= count:
        rng.shuffle(normalized)
        return normalized
    return rng.sample(normalized, count)
