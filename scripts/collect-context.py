from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path
from typing import Any

from loaf_reader.config import DEFAULT_CONFIG, ensure_data_dirs, get_data_dir, normalize_config
from loaf_reader.storage import ConversationStore, read_json


def main() -> int:
    parser = argparse.ArgumentParser(description="Collect visible Codex conversation text")
    parser.add_argument("--title", default="conversation")
    parser.add_argument("--data-dir", default=None)
    parser.add_argument("--samples-jsonl", action="store_true", help="Read generated conversation samples as JSONL")
    parser.add_argument("--samples-file", default=None, help="Read generated conversation samples from a UTF-8 JSONL file")
    parser.add_argument("--sample-size", type=int, default=None, help="Maximum generated samples to keep")
    parser.add_argument("--seed", default=None, help="Optional deterministic sample seed")
    parser.add_argument("--show-generate-count", action="store_true", help="Print configured collect sample count")
    args = parser.parse_args()

    data_dir = Path(args.data_dir).expanduser() if args.data_dir else get_data_dir()
    config = normalize_config(read_json(data_dir / "config.json", {}))
    generate_count = int(config["streamPolicy"]["collectGenerateCount"])
    if args.show_generate_count:
        print(generate_count)
        return 0
    if args.sample_size is None:
        args.sample_size = generate_count
    ensure_data_dirs(data_dir)
    store = ConversationStore(
        data_dir,
        limit_bytes=int(DEFAULT_CONFIG["conversationCacheLimitBytes"]),
        max_items=int(DEFAULT_CONFIG["conversationMaxItems"]),
    )
    if args.samples_jsonl or args.samples_file:
        return _save_jsonl_samples(args, store)

    text = _truncate_text(sys.stdin.read(), int(DEFAULT_CONFIG["singleCollectLimitBytes"]))
    path = store.save(args.title, text)
    payload = {"saved": True, "path": str(path), "bytes": path.stat().st_size}
    print(json.dumps(payload, ensure_ascii=False))
    return 0


def _save_jsonl_samples(args: argparse.Namespace, store: ConversationStore) -> int:
    entries = _load_sample_entries(_read_samples_input(args))
    rng = random.Random(args.seed)
    if args.sample_size <= 0:
        selected: list[dict[str, Any]] = []
    elif len(entries) > args.sample_size:
        selected = rng.sample(entries, args.sample_size)
    else:
        selected = list(entries)
        rng.shuffle(selected)

    paths: list[Path] = []
    limit = int(DEFAULT_CONFIG["singleCollectLimitBytes"])
    for entry in selected:
        text = _entry_text(entry)
        if not text:
            continue
        title = str(entry.get("title") or args.title or "work-report")
        path = store.save(title, _truncate_text(text, limit))
        paths.append(path)

    payload = {
        "saved": bool(paths),
        "count": len(paths),
        "paths": [str(path) for path in paths],
        "bytes": sum(path.stat().st_size for path in paths if path.exists()),
    }
    print(json.dumps(payload, ensure_ascii=False))
    return 0


def _read_samples_input(args: argparse.Namespace) -> str:
    if args.samples_file:
        return Path(args.samples_file).expanduser().read_text(encoding="utf-8-sig")
    return sys.stdin.read()


def _load_sample_entries(raw: str) -> list[dict[str, Any]]:
    raw = raw.strip()
    if not raw:
        return []
    if raw.startswith("["):
        payload = json.loads(raw)
        return [item for item in payload if isinstance(item, dict)]

    entries: list[dict[str, Any]] = []
    for line in raw.splitlines():
        if not line.strip():
            continue
        payload = json.loads(line)
        if isinstance(payload, dict):
            entries.append(payload)
    return entries


def _entry_text(entry: dict[str, Any]) -> str:
    text = entry.get("text") or entry.get("preview") or ""
    if isinstance(text, list):
        text = "\n".join(str(item) for item in text)
    return str(text).strip()


def _truncate_text(text: str, limit: int) -> str:
    encoded = text.encode("utf-8")
    if len(encoded) <= limit:
        return text
    return encoded[:limit].decode("utf-8", errors="ignore")


if __name__ == "__main__":
    raise SystemExit(main())
