from __future__ import annotations

import random
from pathlib import Path
from typing import Any

from .storage import read_json


def load_collected_items(data_dir: Path, limit: int) -> list[dict[str, str]]:
    conversations = data_dir / "conversations"
    paths = sorted(
        conversations.glob("*.json"),
        key=lambda path: path.stat().st_mtime_ns,
        reverse=True,
    )
    items: list[dict[str, str]] = []
    for path in paths:
        payload = read_json(path, {})
        if not isinstance(payload, dict):
            continue
        text = str(payload.get("text") or "").strip()
        if not text:
            continue
        items.append({
            "source": "work",
            "title": str(payload.get("title") or "Codex"),
            "text": text,
        })
        if len(items) >= max(0, limit):
            break
    return items


def choose_fake_item(
    default_items: list[dict[str, str]],
    collected_items: list[dict[str, str]],
    collected_weight: float,
    rng: random.Random,
) -> dict[str, str] | None:
    use_collected = bool(collected_items) and rng.random() < collected_weight
    pool = collected_items if use_collected else default_items
    if not pool:
        pool = collected_items
    if not pool:
        return None
    selected: dict[str, Any] = rng.choice(pool)
    return {
        "source": str(selected.get("source") or "work"),
        "title": str(selected.get("title") or "Codex"),
        "text": str(selected.get("text") or "").strip(),
    }
