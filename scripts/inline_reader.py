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
]


@lru_cache(maxsize=1)
def pages_for(path, mtime_ns):
    return [(index, offset, chapter.title, text)
            for index, chapter in enumerate(load_book_file(path))
            for offset, text in enumerate(_chapter_chunks(chapter.text))]


def read_page(root, page=None, *, turn=None):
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
    if page is None:
        start = (state.get("chapter_index", 0), state.get("paragraph_index", 0))
        page = next((i for i, row in enumerate(pages) if row[:2] >= start), len(pages) - 1)
    if turn is not None:
        step = turn["step"]
        if type(step) is not int or step not in (-1, 1) or type(turn["fromPage"]) is not int:
            raise ValueError
        if turn["bookId"] != active or turn["fromPage"] != page:
            return {"conflict": "changed"}
        if state.get("playing"):
            return {"conflict": "playing"}
        page += step
    if type(page) is not int or not 0 <= page < len(pages):
        raise ValueError
    chapter, offset, title, text = pages[page]
    if turn is not None:
        # Keep the displayed paragraph, even if its animation has not finished.
        position = {"chapter_index": chapter, "paragraph_index": offset}
        bookmarks_path = root / "book-progress.json"
        bookmarks = read_json(bookmarks_path, {})
        bookmarks[active] = position
        write_json(bookmarks_path, bookmarks)
        state.update(position)
        write_json(root / "progress.json", state)
    return {"bookId": active, "page": page, "count": len(pages), "title": title, "text": text}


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
        if name in {"reader_page", "reader_turn"} and isinstance(args, dict):
            turn = name == "reader_turn"
            if turn and set(args) != {"bookId", "fromPage", "step"}:
                raise ValueError
            if not turn and not set(args) <= {"page"}:
                raise ValueError
            try:
                root = get_data_dir()
                with progress_lock(root):
                    data = read_page(root, args.get("page"), turn=args if turn else None)
            except Exception:
                message = "翻段失败，请重新载入书签。" if turn else "请先在侧栏选一本本地书。"
                return {"isError": True, "content": [{"type": "text", "text": message}]}
            # Page data goes to the UI, never into the model-facing text.
            return {"content": [], "_meta": {"reader": data}}
    raise ValueError


def main():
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
