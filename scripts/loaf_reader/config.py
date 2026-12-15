from __future__ import annotations

from copy import deepcopy
import os
from collections.abc import Mapping
from pathlib import Path
from typing import Any

APP_DIR_NAME = ".codex-loaf-reader"

LEGACY_REASONING_DELAYS = {
    "low": 5200,
    "medium": 3600,
    "high": 2400,
    "very-high": 1600,
}

DEFAULT_STREAM_POLICY = {
    "reasoningDelayMs": {
        "low": 3600,
        "medium": 2400,
        "high": 1500,
        "very-high": 900,
    },
    "typewriterCharsPerSecond": {
        "low": 100,
        "medium": 140,
        "high": 180,
        "very-high": 220,
    },
    "modelMixRatios": {
        "balanced": {"fake": 3, "book": 2},
        "work-heavy": {"fake": 4, "book": 1},
        "novel-heavy": {"fake": 2, "book": 3},
        "spark": {"fake": 5, "book": 1},
    },
    "modelDisplayNames": {
        "balanced": "6.2 Sol",
        "work-heavy": "6.2 Astra",
        "novel-heavy": "6.1 Sol",
        "spark": "6.1 Astra",
    },
    "collectFakeWeight": 0.7,
    "collectPoolMaxItems": 50,
    "collectGenerateCount": 50,
}

DEFAULT_CONFIG = {
    "conversationCacheLimitBytes": 20 * 1024 * 1024,
    "singleCollectLimitBytes": 1 * 1024 * 1024,
    "conversationMaxItems": 500,
    "host": "127.0.0.1",
    "preferredPort": 8765,
    "mode": "mixed",
    "speed": "normal",
    "modelProfile": "balanced",
    "bookLibraryPath": "",
    "streamPolicy": DEFAULT_STREAM_POLICY,
}


def normalize_config(raw: Mapping[str, Any] | None = None) -> dict[str, Any]:
    source = raw if isinstance(raw, Mapping) else {}
    config = deepcopy(DEFAULT_CONFIG)
    config.update(dict(source))
    for deprecated_key in ("idleExitSeconds", "themeMode", "languageMode", "bookPaths"):
        config.pop(deprecated_key, None)
    if config.get("speed") in {"low", "medium"}:
        config["speed"] = "normal"
    elif config.get("speed") in {"high", "very-high"}:
        config["speed"] = "fast"
    elif config.get("speed") not in {"normal", "fast"}:
        config["speed"] = DEFAULT_CONFIG["speed"]
    config["streamPolicy"] = _normalize_stream_policy(source.get("streamPolicy"))
    return config


def merge_config(base: Mapping[str, Any], updates: Mapping[str, Any]) -> dict[str, Any]:
    merged = deepcopy(dict(base))
    for key, value in updates.items():
        current = merged.get(key)
        if isinstance(current, Mapping) and isinstance(value, Mapping):
            merged[key] = _merge_mapping(current, value)
        else:
            merged[key] = deepcopy(value)
    return normalize_config(merged)


def public_stream_policy(config: Mapping[str, Any]) -> dict[str, Any]:
    normalized = _normalize_stream_policy(config.get("streamPolicy"))
    return {
        "reasoningDelayMs": normalized["reasoningDelayMs"],
        "typewriterCharsPerSecond": normalized["typewriterCharsPerSecond"],
        "modelDisplayNames": normalized["modelDisplayNames"],
    }


def _normalize_stream_policy(raw: Any) -> dict[str, Any]:
    source = raw if isinstance(raw, Mapping) else {}
    policy = deepcopy(DEFAULT_STREAM_POLICY)

    delays = source.get("reasoningDelayMs")
    if isinstance(delays, Mapping):
        if all(delays.get(level) == value for level, value in LEGACY_REASONING_DELAYS.items()):
            delays = DEFAULT_STREAM_POLICY["reasoningDelayMs"]
        for level, default in DEFAULT_STREAM_POLICY["reasoningDelayMs"].items():
            policy["reasoningDelayMs"][level] = _bounded_int(delays.get(level), default, 0, 60_000)

    typewriter_speeds = source.get("typewriterCharsPerSecond")
    if isinstance(typewriter_speeds, Mapping):
        for level, default in DEFAULT_STREAM_POLICY["typewriterCharsPerSecond"].items():
            policy["typewriterCharsPerSecond"][level] = _bounded_int(
                typewriter_speeds.get(level), default, 1, 1000
            )

    ratios = source.get("modelMixRatios")
    if isinstance(ratios, Mapping):
        for profile, default in DEFAULT_STREAM_POLICY["modelMixRatios"].items():
            candidate = ratios.get(profile)
            if not isinstance(candidate, Mapping):
                continue
            fake = _bounded_int(candidate.get("fake"), -1, 0, 100)
            book = _bounded_int(candidate.get("book"), -1, 0, 100)
            if fake >= 0 and book >= 0 and fake + book > 0:
                policy["modelMixRatios"][profile] = {"fake": fake, "book": book}
            else:
                policy["modelMixRatios"][profile] = deepcopy(default)

    display_names = source.get("modelDisplayNames")
    if isinstance(display_names, Mapping):
        for profile, default in DEFAULT_STREAM_POLICY["modelDisplayNames"].items():
            candidate = display_names.get(profile)
            if isinstance(candidate, str):
                candidate = candidate.strip()
            policy["modelDisplayNames"][profile] = candidate if candidate and len(candidate) <= 40 else default

    weight = source.get("collectFakeWeight")
    if isinstance(weight, (int, float)) and not isinstance(weight, bool) and 0 <= weight <= 1:
        policy["collectFakeWeight"] = float(weight)
    policy["collectPoolMaxItems"] = _bounded_int(
        source.get("collectPoolMaxItems"), int(DEFAULT_STREAM_POLICY["collectPoolMaxItems"]), 1, 500
    )
    policy["collectGenerateCount"] = _bounded_int(
        source.get("collectGenerateCount"), int(DEFAULT_STREAM_POLICY["collectGenerateCount"]), 1, 500
    )
    return policy


def _bounded_int(value: Any, default: int, minimum: int, maximum: int) -> int:
    if isinstance(value, int) and not isinstance(value, bool) and minimum <= value <= maximum:
        return value
    return default


def _merge_mapping(base: Mapping[str, Any], updates: Mapping[str, Any]) -> dict[str, Any]:
    merged = deepcopy(dict(base))
    for key, value in updates.items():
        current = merged.get(key)
        if isinstance(current, Mapping) and isinstance(value, Mapping):
            merged[key] = _merge_mapping(current, value)
        else:
            merged[key] = deepcopy(value)
    return merged


def get_data_dir(env: Mapping[str, str] | None = None) -> Path:
    source = env if env is not None else os.environ
    override = source.get("CODEX_LOAF_READER_HOME")
    if override:
        return Path(override).expanduser()
    return (Path.home() / APP_DIR_NAME).resolve()


def ensure_data_dirs(data_dir: Path) -> None:
    data_dir.mkdir(parents=True, exist_ok=True)
    (data_dir / "conversations").mkdir(parents=True, exist_ok=True)
    (data_dir / "logs").mkdir(parents=True, exist_ok=True)
    (data_dir / "books").mkdir(parents=True, exist_ok=True)

