from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import asdict, fields, replace
from functools import wraps
from pathlib import Path
from typing import Any

from flask import Flask, jsonify, request, send_from_directory

from .books import resolve_library_path, scan_library
from .collected_stream import choose_fake_item, load_collected_items
from .config import DEFAULT_CONFIG, ensure_data_dirs, get_data_dir, merge_config, normalize_config, public_stream_policy
from .fake_stream import build_fake_pool, sample_fake_items
from .formats import SUPPORTED_EXTENSIONS
from .playback_stream import BOOK_CHUNK_TARGET_CHARS, build_next_playback_item
from .player import ContentMessage, MODEL_PROFILES, MODES, SPEEDS, PlayerState
from .security import create_token, redact_sensitive
from .storage import progress_lock, read_json, write_json


def create_app(data_dir: Path | None = None, shutdown_callback: Callable[[], None] | None = None) -> Flask:
    root = Path(__file__).resolve().parents[2]
    static_dir = root / "assets" / "web"
    app = Flask(__name__, static_folder=str(static_dir), static_url_path="")
    app.config["JSON_AS_ASCII"] = False

    data_root = data_dir or get_data_dir()
    ensure_data_dirs(data_root)
    config_path = data_root / "config.json"
    progress_path = data_root / "progress.json"
    book_progress_path = data_root / "book-progress.json"
    session_path = data_root / "session.json"

    config = _load_config(config_path)
    if not config.get("bookLibraryPath"):
        config["bookLibraryPath"] = str(data_root / "books")
        write_json(config_path, config)
    fake_pool = build_fake_pool(pool_size=200)
    runtime: dict[str, Any] = {
        "config": config,
        "queue": [],
        "fake_pool": fake_pool,
        "stream_index": 0,
        "mix_seed": random.randrange(1, 2**31),
        "fake_rng": random.Random(random.randrange(1, 2**31)),
    }

    def with_progress(view):
        @wraps(view)
        def synced(*args, **kwargs):
            with progress_lock(data_root):
                # A conversation card may have moved the bookmark since the last request.
                runtime["state"] = _load_state(progress_path)
                runtime["book_progress"] = read_json(book_progress_path, {})
                return view(*args, **kwargs)
        return synced

    @app.before_request
    def reject_cross_origin_writes():
        if request.method not in {"GET", "HEAD", "OPTIONS"} and not _is_same_origin_request():
            return _error("forbidden", "Cross-origin writes are not allowed", 403)
        return None

    @app.get("/")
    def index():
        index_path = static_dir / "index.html"
        if index_path.exists():
            return send_from_directory(static_dir, "index.html")
        return "Codex Loaf Reader Skill", 200, {"Content-Type": "text/plain; charset=utf-8"}

    @app.get("/api/status")
    @with_progress
    def status():
        current_state: PlayerState = runtime["state"]
        return jsonify({
            "status": "ok",
            "playing": current_state.playing,
            "bookId": current_state.book_id,
            "chapterIndex": current_state.chapter_index,
            "paragraphIndex": current_state.paragraph_index,
            "mode": current_state.mode,
            "speed": current_state.speed,
            "modelProfile": current_state.model_profile,
        })

    @app.post("/api/shutdown")
    @with_progress
    def shutdown():
        if shutdown_callback is None:
            return jsonify({"error": "shutdown_unavailable"}), 503
        runtime["state"] = replace(runtime["state"], playing=False)
        _save_state(progress_path, runtime["state"])
        session_path.unlink(missing_ok=True)
        response = jsonify({"status": "stopping"})
        response.call_on_close(shutdown_callback)
        return response

    @app.get("/api/config")
    def get_config():
        public_config = dict(runtime["config"])
        public_config.pop("localToken", None)
        public_config["streamPolicy"] = public_stream_policy(runtime["config"])
        return jsonify(public_config)

    @app.post("/api/config")
    def update_config():
        payload = request.get_json(silent=True) or {}
        updates: dict[str, Any] = {}
        for key in DEFAULT_CONFIG:
            if key in payload:
                updates[key] = payload[key]
        runtime["config"] = merge_config(runtime["config"], updates)
        if not runtime["config"].get("bookLibraryPath"):
            runtime["config"]["bookLibraryPath"] = str(data_root / "books")
        write_json(config_path, runtime["config"])
        public_config = dict(runtime["config"])
        public_config.pop("localToken", None)
        public_config["streamPolicy"] = public_stream_policy(runtime["config"])
        return jsonify(public_config)

    @app.get("/api/books")
    @with_progress
    def books():
        index = read_json(data_root / "book-index.json", {"books": []})
        return jsonify(_books_with_progress(index, runtime))

    @app.post("/api/books/scan")
    @with_progress
    def scan_books():
        library_path = resolve_library_path(runtime["config"], data_root)
        runtime["config"]["bookLibraryPath"] = str(library_path)
        write_json(config_path, runtime["config"])
        index = scan_library(library_path)
        write_json(data_root / "book-index.json", index)
        return jsonify(_books_with_progress(index, runtime))

    @app.post("/api/books/import")
    @with_progress
    def import_books():
        library_path = resolve_library_path(runtime["config"], data_root)
        library_path.mkdir(parents=True, exist_ok=True)
        files = request.files.getlist("files")
        if not files:
            return _error("missing_file", "No files uploaded", 400)
        for uploaded in files:
            filename = Path(uploaded.filename or "").name
            if not filename:
                continue
            suffix = Path(filename).suffix.lower()
            if suffix not in SUPPORTED_EXTENSIONS:
                continue
            target = _unique_book_path(library_path / filename)
            uploaded.save(target)
        index = scan_library(library_path)
        write_json(data_root / "book-index.json", index)
        return jsonify(_books_with_progress(index, runtime))

    @app.post("/api/stream/next")
    @with_progress
    def stream_next():
        if not runtime["state"].playing:
            return jsonify({"item": None, "playing": False})
        queued = _pop_queued_message(runtime)
        if queued:
            return jsonify({"item": _message_to_stream_item(queued)})
        book_index = read_json(data_root / "book-index.json", {"books": []})
        fake_items = _fake_items_for_request(runtime, data_root, count=1)
        item, next_book_state = build_next_playback_item(
            runtime["state"],
            book_index,
            fake_items,
            stream_index=int(runtime["stream_index"]),
            mix_seed=runtime["mix_seed"],
            mix_ratios=runtime["config"]["streamPolicy"]["modelMixRatios"],
        )
        runtime["stream_index"] = int(runtime["stream_index"]) + 1
        if next_book_state:
            runtime["state"] = next_book_state
            _remember_book_progress(runtime, book_progress_path)
            _save_state(progress_path, runtime["state"])
        return jsonify({"item": item})

    @app.post("/api/player/play")
    @with_progress
    def play():
        runtime["state"] = replace(runtime["state"], playing=True)
        _save_state(progress_path, runtime["state"])
        return jsonify(asdict(runtime["state"]))

    @app.post("/api/player/pause")
    @with_progress
    def pause():
        runtime["state"] = replace(runtime["state"], playing=False)
        _save_state(progress_path, runtime["state"])
        return jsonify(asdict(runtime["state"]))

    @app.post("/api/player/settings")
    @with_progress
    def player_settings():
        payload = request.get_json(silent=True) or {}
        changes: dict[str, Any] = {}
        mode = payload.get("mode")
        speed = payload.get("speed")
        model_profile = payload.get("modelProfile")
        if mode in MODES:
            changes["mode"] = mode
        if speed in SPEEDS:
            changes["speed"] = speed
        if model_profile in MODEL_PROFILES:
            changes["model_profile"] = model_profile
        if changes:
            if "model_profile" in changes and changes["model_profile"] != runtime["state"].model_profile:
                runtime["stream_index"] = 0
            runtime["state"] = replace(runtime["state"], **changes)
            _save_state(progress_path, runtime["state"])
        return jsonify(asdict(runtime["state"]))

    @app.post("/api/player/switch-book")
    @with_progress
    def switch_book():
        payload = request.get_json(silent=True) or {}
        _remember_book_progress(runtime, book_progress_path)
        book_id = payload.get("bookId")
        saved = runtime["book_progress"].get(book_id, {}) if book_id else {}
        runtime["state"] = replace(
            runtime["state"],
            book_id=book_id,
            chapter_index=int(saved.get("chapter_index", 0)),
            paragraph_index=int(saved.get("paragraph_index", 0)),
        )
        _save_state(progress_path, runtime["state"])
        return jsonify(asdict(runtime["state"]))

    @app.post("/api/player/switch-chapter")
    @with_progress
    def switch_chapter():
        payload = request.get_json(silent=True) or {}
        raw_index = payload.get("chapterIndex", 0)
        if isinstance(raw_index, bool) or not isinstance(raw_index, int):
            return _error("invalid_chapter", "chapterIndex must be an integer", 400)
        chapter_index = max(0, raw_index)
        active_book_id = runtime["state"].book_id
        if active_book_id:
            index = read_json(data_root / "book-index.json", {"books": []})
            active_book = next(
                (book for book in index.get("books", []) if book.get("id") == active_book_id),
                None,
            )
            if active_book is not None:
                chapters = list(active_book.get("chapters") or [])
                if chapters:
                    chapter_index = min(chapter_index, len(chapters) - 1)
                else:
                    chapter_index = 0
        runtime["state"] = replace(runtime["state"], chapter_index=chapter_index, paragraph_index=0)
        _remember_book_progress(runtime, book_progress_path)
        _save_state(progress_path, runtime["state"])
        return jsonify(asdict(runtime["state"]))

    @app.post("/api/send-text")
    def send_text():
        if not _is_authorized(request.headers.get("Authorization"), runtime["config"].get("localToken")):
            return _error("unauthorized", "Missing or invalid local token", 401)
        payload = request.get_json(silent=True) or {}
        text = str(payload.get("text", ""))
        message = ContentMessage(
            source=str(payload.get("source", "external")),
            kind=str(payload.get("kind", "content")),
            text=redact_sensitive(text),
        )
        runtime["queue"].append(message)
        return jsonify({"accepted": True, "queued": len(runtime["queue"])})

    return app


def _books_with_progress(index: dict[str, Any], runtime: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    books = []
    for book in index.get("books", []):
        item = dict(book)
        item["progress"] = _progress_for_book(item, runtime)
        books.append(item)
    return {"books": books}


def _progress_for_book(book: dict[str, Any], runtime: dict[str, Any]) -> dict[str, int]:
    state: PlayerState = runtime["state"]
    book_id = str(book.get("id") or "")
    saved = runtime["book_progress"].get(book_id, {}) if book_id else {}
    chapter_index = int(saved.get("chapter_index", saved.get("chapterIndex", 0)) or 0)
    paragraph_index = int(saved.get("paragraph_index", saved.get("paragraphIndex", 0)) or 0)
    if state.book_id == book_id:
        chapter_index = state.chapter_index
        paragraph_index = state.paragraph_index
    percent = _book_progress_percent(book, chapter_index, paragraph_index)
    return {
        "chapterIndex": max(0, chapter_index),
        "paragraphIndex": max(0, paragraph_index),
        "percent": percent,
    }


def _book_progress_percent(book: dict[str, Any], chapter_index: int, paragraph_index: int) -> int:
    chapters = list(book.get("chapters") or [])
    if not chapters:
        return 0
    chapter_units = [_estimated_chapter_chunks(chapter) for chapter in chapters]
    safe_chapter = min(max(chapter_index, 0), len(chapter_units) - 1)
    completed = sum(chapter_units[:safe_chapter]) + min(max(paragraph_index, 0), chapter_units[safe_chapter])
    total = max(sum(chapter_units), 1)
    return min(100, max(0, round((completed / total) * 100)))


def _estimated_chapter_chunks(chapter: dict[str, Any]) -> int:
    length = int(chapter.get("length") or 0)
    return max(1, (length + BOOK_CHUNK_TARGET_CHARS - 1) // BOOK_CHUNK_TARGET_CHARS)


def _load_config(path: Path) -> dict[str, Any]:
    config = normalize_config(read_json(path, {}))
    if not config.get("localToken"):
        config["localToken"] = create_token()
        write_json(path, config)
    return config


def _load_state(path: Path) -> PlayerState:
    payload = read_json(path, {})
    if not isinstance(payload, dict):
        return PlayerState()
    allowed = {field.name for field in fields(PlayerState)}
    values = {key: value for key, value in payload.items() if key in allowed}
    if values.get("speed") in {"low", "medium"}:
        values["speed"] = "normal"
    elif values.get("speed") in {"high", "very-high"}:
        values["speed"] = "fast"
    try:
        return PlayerState(**values)
    except TypeError:
        return PlayerState()


def _save_state(path: Path, state: PlayerState) -> None:
    write_json(path, asdict(state))


def _pop_queued_message(runtime: dict[str, Any]) -> ContentMessage | None:
    queue = runtime["queue"]
    if not queue:
        return None
    return queue.pop(0)


def _fake_items_for_request(runtime: dict[str, Any], data_root: Path, count: int) -> list[dict[str, str]]:
    policy = runtime["config"]["streamPolicy"]
    collected = load_collected_items(data_root, int(policy["collectPoolMaxItems"]))
    defaults = sample_fake_items(runtime["fake_pool"], count=count)
    rng: random.Random = runtime["fake_rng"]
    selected = [
        choose_fake_item([default], collected, float(policy["collectFakeWeight"]), rng)
        for default in defaults
    ]
    return [item for item in selected if item]


def _message_to_stream_item(message: ContentMessage) -> dict[str, str]:
    return {
        "source": message.source,
        "title": message.kind or message.source,
        "text": message.text.strip(),
    }


def _remember_book_progress(runtime: dict[str, Any], path: Path) -> None:
    state: PlayerState = runtime["state"]
    if not state.book_id:
        return
    runtime["book_progress"][state.book_id] = {
        "chapter_index": state.chapter_index,
        "paragraph_index": state.paragraph_index,
    }
    write_json(path, runtime["book_progress"])


def _unique_book_path(path: Path) -> Path:
    if not path.exists():
        return path
    stem = path.stem
    suffix = path.suffix
    for index in range(2, 1000):
        candidate = path.with_name(f"{stem}-{index}{suffix}")
        if not candidate.exists():
            return candidate
    raise RuntimeError(f"Could not allocate unique filename for {path.name}")


def _is_authorized(header: str | None, token: str | None) -> bool:
    if not header or not token:
        return False
    return header == f"Bearer {token}"


def _is_same_origin_request() -> bool:
    if request.headers.get("Sec-Fetch-Site", "").lower() == "cross-site":
        return False
    origin = request.headers.get("Origin")
    if not origin:
        return True
    return origin.rstrip("/") == request.host_url.rstrip("/")


def _error(code: str, message: str, status: int):
    return jsonify({"error": {"code": code, "message": message}}), status
