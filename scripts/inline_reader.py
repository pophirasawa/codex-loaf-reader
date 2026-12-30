"""Local MCP Apps reader. The browser service need not be running."""
from __future__ import annotations

import json
import sys
from functools import lru_cache
from pathlib import Path

from loaf_reader.config import get_data_dir
from loaf_reader.formats import load_book_file
from loaf_reader.playback_stream import _chapter_chunks
from loaf_reader.storage import progress_lock, read_json, write_json

URI = "ui://widget/loaf-reader-v2.html"
# Older threads can retain their original resource URI across plugin updates.
LEGACY_URI = "ui://widget/loaf-reader-v1.html"
# Codex replaces the previous installation directory while its MCP process may
# still be serving a thread. Keep this process's matching UI in memory.
HTML = (Path(__file__).resolve().parents[1] / "assets" / "inline.html").read_text(encoding="utf-8")
RESOURCE = {"uri": URI, "name": "Loaf Reader", "mimeType": "text/html;profile=mcp-app"}
VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")


def tool(name, description, properties, ui, *, write=False):
    schema = {"type": "object", "properties": properties, "additionalProperties": False}
    if write:
        schema["required"] = list(properties)
    return {
        "name": name, "description": description,
        "inputSchema": schema,
        "annotations": {"readOnlyHint": not write, "openWorldHint": False, "destructiveHint": False},
        "_meta": {"ui": ui},
    }


TOOLS = [
    tool("open_reader", "Open the local reading card in this conversation when asked to read inline.",
         {}, {"resourceUri": URI, "preferredModelDisplayMode": "inline"}),
    tool("reader_page", "Display a page in the local reading card.",
         {"page": {"type": "integer", "minimum": 0}}, {"visibility": ["app"]}),
    tool("reader_turn", "Move one paragraph and save the shared local bookmark.",
         {"bookId": {"type": "string"}, "fromPage": {"type": "integer", "minimum": 0},
          "step": {"type": "integer", "enum": [-1, 1]}}, {"visibility": ["app"]}, write=True),
    tool("reader_chapters", "List jumpable entries for the active local item.",
         {"query": {"type": "string"}, "offset": {"type": "integer", "minimum": 0},
          "limit": {"type": "integer", "minimum": 1, "maximum": 200}}, {"visibility": ["app"]}),
    tool("reader_jump", "Jump to a selected entry and save the shared local bookmark.",
         {"bookId": {"type": "string"}, "fromPage": {"type": "integer", "minimum": 0},
          "chapterIndex": {"type": "integer", "minimum": 0}}, {"visibility": ["app"]}, write=True),
    tool("reader_books", "List available local items for switching inside the card.",
         {"query": {"type": "string"}}, {"visibility": ["app"]}),
    tool("reader_switch_book", "Switch the active local item and restore its shared bookmark.",
         {"bookId": {"type": "string"}, "fromPage": {"type": "integer", "minimum": 0},
          "targetBookId": {"type": "string"}}, {"visibility": ["app"]}, write=True),
]


@lru_cache(maxsize=1)
def pages_for(path, mtime_ns):
    return [(index, offset, chapter.title, text)
            for index, chapter in enumerate(load_book_file(path))
            for offset, text in enumerate(_chapter_chunks(chapter.text))]


def _active_pages(root):
    # Caller holds progress_lock, including while checking the previous position.
    state = read_json(root / "progress.json", {})
    books = read_json(root / "book-index.json", {}).get("books", [])
    active = state.get("book_id")
    entry = next((b for b in books if active and b.get("id") == active), None)
    if not entry:
        raise ValueError
    path = Path(entry["path"]).resolve(strict=True)
    if not path.is_relative_to((root / "books").resolve()) or not path.is_file():
        raise ValueError
    pages = pages_for(path, path.stat().st_mtime_ns)
    if not pages:
        raise ValueError
    return state, active, pages


def _current_page_index(state, pages):
    start = (state.get("chapter_index", 0), state.get("paragraph_index", 0))
    return next((i for i, row in enumerate(pages) if row[:2] >= start), len(pages) - 1)


def _save_position(root, state, active, chapter, offset):
    position = {"chapter_index": chapter, "paragraph_index": offset}
    bookmarks_path = root / "book-progress.json"
    bookmarks = read_json(bookmarks_path, {})
    bookmarks[active] = position
    write_json(bookmarks_path, bookmarks)
    state.update(position)
    write_json(root / "progress.json", state)


def _chapters_from_pages(pages):
    entries = []
    seen = None
    for page_index, (chapter_index, _offset, title, _text) in enumerate(pages):
        if chapter_index != seen:
            entries.append({"index": chapter_index, "page": page_index, "title": title, "paragraphs": 1})
            seen = chapter_index
        else:
            entries[-1]["paragraphs"] += 1
    return entries


def _progress_percent(book, chapter_index, paragraph_index):
    chapters = list(book.get("chapters") or [])
    if not chapters:
        return 0
    units = [max(1, (int(ch.get("length") or 0) + 199) // 200) for ch in chapters]
    safe = min(max(int(chapter_index or 0), 0), len(units) - 1)
    done = sum(units[:safe]) + min(max(int(paragraph_index or 0), 0), units[safe])
    return min(100, max(0, round((done / max(sum(units), 1)) * 100)))


def _resolve_indexed_book(root, entry):
    if not entry:
        raise ValueError
    path = Path(entry["path"]).resolve(strict=True)
    if not path.is_relative_to((root / "books").resolve()) or not path.is_file():
        raise ValueError
    return path


def list_books(root, query=""):
    if not isinstance(query, str):
        raise ValueError
    state = read_json(root / "progress.json", {})
    bookmarks = read_json(root / "book-progress.json", {})
    active = state.get("book_id")
    needle = query.strip().casefold()
    items = []
    for entry in read_json(root / "book-index.json", {}).get("books", []):
        book_id = str(entry.get("id") or "")
        if not book_id:
            continue
        try:
            path = _resolve_indexed_book(root, entry)
        except Exception:
            continue
        title = str(entry.get("title") or path.stem)
        if needle and needle not in title.casefold():
            continue
        saved = bookmarks.get(book_id, {})
        ch_idx = state.get("chapter_index", 0) if book_id == active else saved.get("chapter_index", 0)
        p_idx = state.get("paragraph_index", 0) if book_id == active else saved.get("paragraph_index", 0)
        items.append({
            "id": book_id,
            "title": title,
            "format": str(entry.get("format") or path.suffix.lower()),
            "chapterCount": int(entry.get("chapterCount") or len(entry.get("chapters") or [])),
            "percent": _progress_percent(entry, ch_idx, p_idx),
        })
    return {"activeBookId": active, "items": items}


def switch_book_page(root, book_id, from_page, target_book_id):
    if type(from_page) is not int or from_page < 0:
        raise ValueError
    if not isinstance(book_id, str) or not isinstance(target_book_id, str) or not target_book_id:
        raise ValueError
    state, active, pages = _active_pages(root)
    current_page = _current_page_index(state, pages)
    if book_id != active or from_page != current_page:
        return {"conflict": "changed"}
    if state.get("playing"):
        return {"conflict": "playing"}

    books = read_json(root / "book-index.json", {}).get("books", [])
    target_entry = next((b for b in books if b.get("id") == target_book_id), None)
    target_path = _resolve_indexed_book(root, target_entry)
    target_pages = pages_for(target_path, target_path.stat().st_mtime_ns)
    if not target_pages:
        raise ValueError

    cur_chapter, cur_offset, _cur_title, _cur_text = pages[current_page]
    bookmarks_path = root / "book-progress.json"
    bookmarks = read_json(bookmarks_path, {})
    bookmarks[active] = {"chapter_index": cur_chapter, "paragraph_index": cur_offset}
    write_json(bookmarks_path, bookmarks)

    saved = bookmarks.get(target_book_id, {})
    target_state = {
        **state,
        "book_id": target_book_id,
        "chapter_index": int(saved.get("chapter_index", 0) or 0),
        "paragraph_index": int(saved.get("paragraph_index", 0) or 0),
    }
    target_page = _current_page_index(target_state, target_pages)
    chapter, offset, title, text = target_pages[target_page]
    target_state["chapter_index"] = chapter
    target_state["paragraph_index"] = offset
    write_json(root / "progress.json", target_state)
    return {
        "bookId": target_book_id, "page": target_page, "count": len(target_pages),
        "chapterIndex": chapter, "title": title, "text": text,
    }


def read_chapters(root, query="", offset=None, limit=80):
    if not isinstance(query, str):
        raise ValueError
    if offset is not None and (type(offset) is not int or offset < 0):
        raise ValueError
    if type(limit) is not int or not 1 <= limit <= 200:
        raise ValueError
    state, active, pages = _active_pages(root)
    chapters = _chapters_from_pages(pages)
    current_page = _current_page_index(state, pages)
    active_chapter = pages[current_page][0]
    needle = query.strip().casefold()
    indexed = [{"position": pos, **row} for pos, row in enumerate(chapters)]
    matched = [row for row in indexed if needle in row["title"].casefold()] if needle else indexed
    active_pos = next((pos for pos, row in enumerate(chapters) if row["index"] == active_chapter), 0)
    if offset is None:
        start = 0 if needle else max(0, active_pos - 10)
    else:
        start = min(offset, len(matched))
    items = matched[start:start + limit]
    return {
        "bookId": active,
        "page": current_page,
        "count": len(pages),
        "activeChapter": active_chapter,
        "activePosition": active_pos,
        "total": len(chapters),
        "filteredTotal": len(matched),
        "offset": start,
        "items": items,
    }


def read_page(root, page=None, *, turn=None, jump=None):
    state, active, pages = _active_pages(root)
    if page is None:
        page = _current_page_index(state, pages)
    if turn is not None:
        step = turn["step"]
        if type(step) is not int or step not in (-1, 1) or type(turn["fromPage"]) is not int:
            raise ValueError
        if turn["bookId"] != active or turn["fromPage"] != page:
            return {"conflict": "changed"}
        if state.get("playing"):
            return {"conflict": "playing"}
        page += step
    if jump is not None:
        chapter_index = jump["chapterIndex"]
        if type(chapter_index) is not int or chapter_index < 0 or type(jump["fromPage"]) is not int:
            raise ValueError
        if jump["bookId"] != active or jump["fromPage"] != page:
            return {"conflict": "changed"}
        if state.get("playing"):
            return {"conflict": "playing"}
        target = next((i for i, row in enumerate(pages) if row[0] == chapter_index), None)
        if target is None:
            raise ValueError
        page = target
    if type(page) is not int or not 0 <= page < len(pages):
        raise ValueError
    chapter, offset, title, text = pages[page]
    if turn is not None or jump is not None:
        # Keep the displayed paragraph, even if its animation has not finished.
        _save_position(root, state, active, chapter, offset)
    return {
        "bookId": active, "page": page, "count": len(pages),
        "chapterIndex": chapter, "title": title, "text": text,
    }


def dispatch(method, params):
    if method == "initialize":
        version = params.get("protocolVersion")
        return {"protocolVersion": version if version in VERSIONS else VERSIONS[0],
                "capabilities": {"tools": {}, "resources": {}},
                "serverInfo": {"name": "loaf", "version": "0.2.3"}}
    if method == "ping":
        return {}
    if method == "tools/list":
        return {"tools": TOOLS}
    if method == "resources/list":
        return {"resources": [RESOURCE]}
    if method == "resources/templates/list":
        return {"resourceTemplates": []}
    if method == "resources/read":
        uri = params.get("uri")
        if uri not in (URI, LEGACY_URI):
            raise ValueError
        return {"contents": [{**RESOURCE, "uri": uri, "text": HTML}]}
    if method == "tools/call":
        args = params.get("arguments", {})
        if params.get("name") == "open_reader" and not args:
            return {"content": [{"type": "text", "text": "已请求显示本地阅读卡片。"}]}
        name = params.get("name")
        if name == "reader_books" and isinstance(args, dict):
            if not set(args) <= {"query"}:
                raise ValueError
            try:
                root = get_data_dir()
                with progress_lock(root):
                    data = list_books(root, args.get("query", ""))
            except Exception:
                return {"isError": True, "content": [{"type": "text", "text": "暂无法读取书目列表。"}]}
            return {"content": [], "_meta": {"reader": data}}
        if name == "reader_switch_book" and isinstance(args, dict):
            if set(args) != {"bookId", "fromPage", "targetBookId"}:
                raise ValueError
            try:
                root = get_data_dir()
                with progress_lock(root):
                    data = switch_book_page(root, args["bookId"], args["fromPage"], args["targetBookId"])
            except Exception:
                return {"isError": True, "content": [{"type": "text", "text": "切换失败，请重新载入书签。"}]}
            return {"content": [], "_meta": {"reader": data}}
        if name == "reader_chapters" and isinstance(args, dict):
            if not set(args) <= {"query", "offset", "limit"}:
                raise ValueError
            try:
                root = get_data_dir()
                with progress_lock(root):
                    data = read_chapters(
                        root,
                        args.get("query", ""),
                        args.get("offset"),
                        args.get("limit", 80),
                    )
            except Exception:
                return {"isError": True, "content": [{"type": "text", "text": "暂无法读取来源列表。"}]}
            return {"content": [], "_meta": {"reader": data}}
        if name in {"reader_page", "reader_turn", "reader_jump"} and isinstance(args, dict):
            turn = name == "reader_turn"
            jump = name == "reader_jump"
            if turn and set(args) != {"bookId", "fromPage", "step"}:
                raise ValueError
            if jump and set(args) != {"bookId", "fromPage", "chapterIndex"}:
                raise ValueError
            if not turn and not jump and not set(args) <= {"page"}:
                raise ValueError
            try:
                root = get_data_dir()
                with progress_lock(root):
                    data = read_page(
                        root,
                        args.get("page"),
                        turn=args if turn else None,
                        jump=args if jump else None,
                    )
            except Exception:
                message = "切换失败，请重新载入书签。" if (turn or jump) else "请先在侧栏选一本本地书。"
                return {"isError": True, "content": [{"type": "text", "text": message}]}
            # Page data goes to the UI, never into the model-facing text.
            return {"content": [], "_meta": {"reader": data}}
    raise ValueError


def main():
    # Codex Desktop on Windows pipes raw UTF-8 without PYTHONUTF8=1, so avoid GBK stdin decoding.
    if hasattr(sys.stdin, "reconfigure"):
        sys.stdin.reconfigure(encoding="utf-8")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    for line in sys.stdin:
        message = None
        try:
            message = json.loads(line)
            if "id" not in message:
                continue
            result = dispatch(message["method"], message.get("params") or {})
            response = {"result": result}
        except (KeyError, TypeError, ValueError, AttributeError, OSError):
            response = {"error": {"code": -32602, "message": "Invalid reader request"}}
        request_id = message.get("id") if isinstance(message, dict) else None
        print(json.dumps({"jsonrpc": "2.0", "id": request_id, **response}), flush=True)


if __name__ == "__main__":
    main()
