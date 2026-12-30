import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from scripts.loaf_reader.app import create_app


ROOT = Path(__file__).resolve().parents[1]


class InlineReaderTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.books = self.folder / "books"
        self.books.mkdir()
        self.book = self.books / "sample.txt"
        self.book.write_text("风" * 400 + "雨" * 400, encoding="utf-8")
        self.index(self.book)
        self.progress = self.folder / "progress.json"
        self.progress.write_text(json.dumps({"book_id": "demo", "chapter_index": 0, "paragraph_index": 1}))

    def index(self, path):
        data = {"books": [{"id": "demo", "path": str(path)}]}
        (self.folder / "book-index.json").write_text(json.dumps(data))

    def request(self, method, **params):
        raw = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params})
        call = subprocess.run(
            [sys.executable, "-B", str(ROOT / "scripts/inline_reader.py")],
            input=raw + "\n", capture_output=True, check=True, text=True, timeout=5,
            env={**os.environ, "CODEX_LOAF_READER_HOME": str(self.folder)},
        )
        return json.loads(call.stdout)["result"]

    def test_card_discovery(self):
        tools = self.request("tools/list")["tools"]
        self.assertEqual(tools[1]["_meta"]["ui"]["visibility"], ["app"])
        self.assertEqual(tools[2]["name"], "reader_turn")
        self.assertEqual(tools[2]["_meta"]["ui"]["visibility"], ["app"])
        self.assertFalse(tools[2]["annotations"]["readOnlyHint"])
        self.assertTrue(tools[1]["annotations"]["readOnlyHint"])
        ui = tools[0]["_meta"]["ui"]
        self.assertEqual(ui["preferredModelDisplayMode"], "inline")
        resource = self.request("resources/read", uri=ui["resourceUri"])["contents"][0]
        self.assertIn("ui/notifications/host-context-changed", resource["text"])
        self.assertIn("ui/initialize", resource["text"])
        self.assertIn("tools/call", resource["text"])
        self.assertNotIn("innerHTML", resource["text"])

    def test_old_and_current_card_uris_survive_upgrade_in_same_process(self):
        root = self.folder / "install"
        shutil.copytree(ROOT / "scripts", root / "scripts")
        (root / "assets").mkdir()
        html = root / "assets/inline.html"
        shutil.copy2(ROOT / "assets/inline.html", html)
        with subprocess.Popen(
            [sys.executable, "-B", str(root / "scripts/inline_reader.py")],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
            env={**os.environ, "CODEX_LOAF_READER_HOME": str(self.folder)},
        ) as proc:
            def call(method, **params):
                request = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
                print(json.dumps(request), file=proc.stdin, flush=True)
                return json.loads(proc.stdout.readline())
            try:
                uri = call("resources/list")["result"]["resources"][0]["uri"]
                original = call("resources/read", uri=uri)["result"]["contents"][0]
                html.unlink()
                for requested in ["ui://widget/loaf-reader-v1.html", uri, uri]:
                    result = call("resources/read", uri=requested)["result"]["contents"][0]
                    self.assertEqual(result["uri"], requested)
                    self.assertEqual(result["text"], original["text"])
                    self.assertIn("reader_turn", result["text"])
                self.assertIn("error", call("resources/read", uri="ui://widget/unrelated.html"))
            finally:
                proc.stdin.close()

    def test_pagination_uses_ui_metadata_and_leaves_saved_progress_alone(self):
        before = self.progress.read_bytes()
        initial = self.request("tools/call", name="reader_page")
        self.assertEqual(initial["content"], [])
        self.assertEqual(initial["_meta"]["reader"]["page"], 1)
        self.assertIn("风", initial["_meta"]["reader"]["text"])
        result = self.request("tools/call", name="reader_page", arguments={"page": 2})
        self.assertIn("雨", result["_meta"]["reader"]["text"])
        self.assertEqual(self.progress.read_bytes(), before)

    def turn(self, page, step, book="demo"):
        return self.request("tools/call", name="reader_turn",
                            arguments={"bookId": book, "fromPage": page, "step": step})

    def current(self):
        return self.request("tools/call", name="reader_page")["_meta"]["reader"]

    def test_saved_position_survives_restart_and_chapter_boundaries(self):
        self.book.write_text("第一章\n" + "风" * 400 + "\n第二章\n" + "雨" * 400, encoding="utf-8")
        original = json.loads(self.progress.read_text())
        original.update({"mode": "reading", "speed": "fast", "playing": False})
        self.progress.write_text(json.dumps(original))
        other = {"chapter_index": 7, "paragraph_index": 5}
        bookmarks = self.folder / "book-progress.json"
        bookmarks.write_text(json.dumps({"another": other}))
        result = self.turn(1, 1)
        self.assertEqual(result["content"], [])
        self.assertEqual(result["_meta"]["reader"], self.current())
        self.assertEqual(self.current()["title"], "第二章")
        position = {"chapter_index": 1, "paragraph_index": 0}
        self.assertEqual(json.loads(self.progress.read_text()), original | position)
        self.assertEqual(json.loads(bookmarks.read_text()), {"another": other, "demo": position})
        self.turn(2, -1)
        self.assertEqual(self.current()["page"], 1)
        self.assertEqual(json.loads(self.progress.read_text()), original)

    def test_open_sidebar_and_card_share_one_cursor(self):
        client = create_app(self.folder).test_client()
        self.assertEqual(client.get("/api/status").json["paragraphIndex"], 1)
        self.turn(1, 1)
        self.assertEqual(client.get("/api/status").json["paragraphIndex"], 2)
        self.assertEqual(client.get("/api/books").json["books"][0]["progress"]["paragraphIndex"], 2)
        client.post("/api/player/pause")
        client.post("/api/player/settings", json={"mode": "reading"})
        client.post("/api/player/switch-book", json={"bookId": "second"})
        self.assertTrue(self.turn(2, 1).get("isError"))
        client.post("/api/player/switch-book", json={"bookId": "demo"})
        self.assertEqual(self.current()["page"], 2)
        client.post("/api/player/play")
        self.assertEqual(self.turn(2, 1)["_meta"]["reader"]["conflict"], "playing")
        item = client.post("/api/stream/next").json["item"]
        self.assertTrue(item["text"].startswith("雨"))
        client.post("/api/player/pause")
        self.assertEqual(self.current()["page"], 3)
        self.assertEqual(self.turn(2, -1)["_meta"]["reader"]["conflict"], "changed")
        self.assertEqual(self.current()["page"], 3)

    def test_two_cards_cannot_overwrite_each_other(self):
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda step: self.turn(1, step)["_meta"]["reader"], [-1, 1]))
        self.assertEqual(sum(row.get("conflict") == "changed" for row in results), 1)
        winner = next(row for row in results if "page" in row)
        self.assertEqual(winner, self.current())
        self.assertEqual(self.turn(winner["page"], 1, "other")["_meta"]["reader"]["conflict"], "changed")
        self.assertEqual(winner, self.current())

    def test_turn_validation_and_book_ends(self):
        for step in [0, 2, -2, True, "1"]:
            self.assertTrue(self.turn(1, step)["isError"])
        self.assertEqual(self.current()["page"], 1)
        self.turn(1, -1)
        self.assertTrue(self.turn(0, -1)["isError"])
        self.assertEqual(self.current()["page"], 0)
        for page in range(3):
            self.turn(page, 1)
        self.assertTrue(self.turn(3, 1)["isError"])
        self.assertEqual(self.current()["page"], 3)

    def test_reject_invalid_pages_and_outside_paths(self):
        for page in [-1, 1000000, "path", True]:
            result = self.request("tools/call", name="reader_page", arguments={"page": page})
            self.assertTrue(result["isError"])
            self.assertNotIn("_meta", result)
        self.index(self.book.rename(self.folder / "outside.txt"))
        self.assertTrue(self.request("tools/call", name="reader_page")["isError"])

    def test_reader_chapters_and_jump_stay_app_only_and_share_bookmarks(self):
        self.book.write_text(
            "第一章 起\n" + "甲" * 400 + "\n第二章 承\n" + "乙" * 400 + "\n第三章 转\n" + "丙" * 400,
            encoding="utf-8",
        )
        tools = self.request("tools/list")["tools"]
        self.assertEqual(tools[3]["name"], "reader_chapters")
        self.assertEqual(tools[3]["_meta"]["ui"]["visibility"], ["app"])
        self.assertTrue(tools[3]["annotations"]["readOnlyHint"])
        self.assertEqual(tools[4]["name"], "reader_jump")
        self.assertEqual(tools[4]["_meta"]["ui"]["visibility"], ["app"])
        self.assertFalse(tools[4]["annotations"]["readOnlyHint"])

        listed = self.request("tools/call", name="reader_chapters", arguments={"query": "第三"})
        self.assertEqual(listed["content"], [])
        data = listed["_meta"]["reader"]
        self.assertEqual(data["total"], 3)
        self.assertEqual(data["filteredTotal"], 1)
        self.assertEqual(data["items"][0]["index"], 2)

        jumped = self.request(
            "tools/call", name="reader_jump",
            arguments={"bookId": "demo", "fromPage": 1, "chapterIndex": 2},
        )
        self.assertEqual(jumped["content"], [])
        self.assertEqual(jumped["_meta"]["reader"]["title"], "第三章 转")
        self.assertEqual(jumped["_meta"]["reader"]["chapterIndex"], 2)
        self.assertEqual(json.loads(self.progress.read_text())["chapter_index"], 2)
        self.assertEqual(json.loads(self.progress.read_text())["paragraph_index"], 0)
        bookmarks = json.loads((self.folder / "book-progress.json").read_text())
        self.assertEqual(bookmarks["demo"], {"chapter_index": 2, "paragraph_index": 0})

        stale = self.request(
            "tools/call", name="reader_jump",
            arguments={"bookId": "demo", "fromPage": 1, "chapterIndex": 0},
        )
        self.assertEqual(stale["_meta"]["reader"]["conflict"], "changed")

        for bad in [-1, 999, True, "2"]:
            res = self.request(
                "tools/call", name="reader_jump",
                arguments={"bookId": "demo", "fromPage": jumped["_meta"]["reader"]["page"], "chapterIndex": bad},
            )
            self.assertTrue(res["isError"])

    def test_utf8_stdin_handles_non_ascii_book_id_and_query_without_pythonutf8(self):
        book_path = self.books / "中文示例.txt"
        book_path.write_text("第一章 示例标题\n" + "甲" * 400, encoding="utf-8")
        book_id = "中文-demo"
        (self.folder / "book-index.json").write_text(
            json.dumps({"books": [{"id": book_id, "path": str(book_path)}]}, ensure_ascii=False),
            encoding="utf-8",
        )
        self.progress.write_text(
            json.dumps({"book_id": book_id, "chapter_index": 0, "paragraph_index": 0}, ensure_ascii=False),
            encoding="utf-8",
        )
        clean_env = {k: v for k, v in os.environ.items() if not k.upper().startswith(("PYTHON", "LC_", "LANG"))}
        clean_env["CODEX_LOAF_READER_HOME"] = str(self.folder)
        clean_env["PYTHONUTF8"] = "0"
        requests = [
            {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "reader_chapters", "arguments": {"query": "示例标题"}}},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "reader_turn", "arguments": {"bookId": book_id, "fromPage": 0, "step": 1}}},
        ]
        raw_input = ("\n".join(json.dumps(r, ensure_ascii=False) for r in requests) + "\n").encode("utf-8")
        call = subprocess.run(
            [sys.executable, "-B", str(ROOT / "scripts/inline_reader.py")],
            input=raw_input, capture_output=True, check=True, timeout=5, env=clean_env,
        )
        replies = [json.loads(line) for line in call.stdout.decode("utf-8").splitlines() if line.strip()]
        self.assertEqual(replies[0]["result"]["_meta"]["reader"]["filteredTotal"], 1)
        self.assertEqual(replies[1]["result"]["_meta"]["reader"]["page"], 1)

    def test_reader_books_and_switch_book_restore_bookmarks_and_guard_conflicts(self):
        second = self.books / "second.txt"
        second.write_text("序章\n" + "乙" * 400 + "\n第一章\n" + "丙" * 400, encoding="utf-8")
        index_data = {
            "books": [
                {"id": "demo", "title": "示例一", "path": str(self.book), "format": ".txt", "chapterCount": 1},
                {"id": "second", "title": "示例二", "path": str(second), "format": ".txt", "chapterCount": 2},
            ]
        }
        (self.folder / "book-index.json").write_text(json.dumps(index_data, ensure_ascii=False), encoding="utf-8")
        (self.folder / "book-progress.json").write_text(
            json.dumps({"second": {"chapter_index": 1, "paragraph_index": 0}}, ensure_ascii=False),
            encoding="utf-8",
        )

        tools = self.request("tools/list")["tools"]
        self.assertEqual(tools[5]["name"], "reader_books")
        self.assertEqual(tools[5]["_meta"]["ui"]["visibility"], ["app"])
        self.assertTrue(tools[5]["annotations"]["readOnlyHint"])
        self.assertEqual(tools[6]["name"], "reader_switch_book")
        self.assertEqual(tools[6]["_meta"]["ui"]["visibility"], ["app"])
        self.assertFalse(tools[6]["annotations"]["readOnlyHint"])

        listed = self.request("tools/call", name="reader_books")
        self.assertEqual(listed["content"], [])
        self.assertEqual(listed["_meta"]["reader"]["activeBookId"], "demo")
        self.assertEqual([b["id"] for b in listed["_meta"]["reader"]["items"]], ["demo", "second"])

        filtered = self.request("tools/call", name="reader_books", arguments={"query": "示例二"})
        self.assertEqual(filtered["content"], [])
        self.assertEqual([b["id"] for b in filtered["_meta"]["reader"]["items"]], ["second"])

        switched = self.request(
            "tools/call", name="reader_switch_book",
            arguments={"bookId": "demo", "fromPage": 1, "targetBookId": "second"},
        )
        self.assertEqual(switched["content"], [])
        self.assertEqual(switched["_meta"]["reader"]["bookId"], "second")
        self.assertEqual(switched["_meta"]["reader"]["title"], "第一章")
        bookmarks = json.loads((self.folder / "book-progress.json").read_text(encoding="utf-8"))
        self.assertEqual(bookmarks["demo"], {"chapter_index": 0, "paragraph_index": 1})

        stale = self.request(
            "tools/call", name="reader_switch_book",
            arguments={"bookId": "demo", "fromPage": 1, "targetBookId": "second"},
        )
        self.assertEqual(stale["_meta"]["reader"]["conflict"], "changed")

        outside = self.folder / "secret.txt"
        outside.write_text("nope", encoding="utf-8")
        index_data["books"].append({"id": "escape", "path": str(outside)})
        (self.folder / "book-index.json").write_text(json.dumps(index_data, ensure_ascii=False), encoding="utf-8")
        listed_after = self.request("tools/call", name="reader_books")["_meta"]["reader"]["items"]
        self.assertNotIn("escape", [b["id"] for b in listed_after])
        bad_switch = self.request(
            "tools/call", name="reader_switch_book",
            arguments={"bookId": "second", "fromPage": switched["_meta"]["reader"]["page"], "targetBookId": "escape"},
        )
        self.assertTrue(bad_switch["isError"])
