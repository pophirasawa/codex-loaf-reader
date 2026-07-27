from __future__ import annotations

from dataclasses import dataclass

from .config import DEFAULT_STREAM_POLICY

MODES = ["reading", "mixed", "disguise"]

MODEL_PROFILES = tuple(DEFAULT_STREAM_POLICY["modelMixRatios"])

SPEEDS = ["normal", "fast"]


@dataclass(frozen=True)
class ContentMessage:
    source: str
    kind: str
    text: str


@dataclass(frozen=True)
class PlayerState:
    book_id: str | None = None
    chapter_index: int = 0
    paragraph_index: int = 0
    mode: str = "mixed"
    speed: str = "normal"
    model_profile: str = "balanced"
    playing: bool = False
