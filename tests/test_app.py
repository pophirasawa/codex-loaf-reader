import json
import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from unittest import mock

from scripts.loaf_reader.app import create_app
from scripts.loaf_reader.config import DEFAULT_STREAM_POLICY
from scripts.loaf_reader.playback_stream import _mixed_source_at
from scripts.loaf_reader.player import MODEL_PROFILES
from scripts.loaf_reader.storage import ConversationStore


class AppTests(unittest.TestCase):
    def start_player(self, client):
        response = client.post("/api/player/play")
        self.assertEqual(response.status_code, 200)

    def test_status(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = create_app(Path(tmp))
            client = app.test_client()
            response = client.get("/api/status")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.get_json()["status"], "ok")

    def test_shutdown_saves_stopped_state_clears_session_and_closes_response_first(self):
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            session_path = data_dir / "session.json"
            shutdown_callback = mock.Mock()
            app = create_app(data_dir, shutdown_callback=shutdown_callback)
            client = app.test_client()
            session_path.write_text(json.dumps({"pid": 1234}), encoding="utf-8")
            client.post("/api/player/play")

            response = client.post("/api/shutdown")

            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.get_json(), {"status": "stopping"})
            self.assertFalse(client.get("/api/status").get_json()["playing"])
            self.assertFalse(session_path.exists())
            shutdown_callback.assert_not_called()
            response.close()
            shutdown_callback.assert_called_once_with()

    def test_shutdown_rejects_cross_origin_requests(self):
        with tempfile.TemporaryDirectory() as tmp:
            shutdown_callback = mock.Mock()
            app = create_app(Path(tmp), shutdown_callback=shutdown_callback)
            client = app.test_client()

            response = client.post(
                "/api/shutdown",
                headers={"Origin": "https://example.invalid", "Sec-Fetch-Site": "cross-site"},
            )

            self.assertEqual(response.status_code, 403)
            shutdown_callback.assert_not_called()

    def test_all_mutating_routes_reject_cross_origin_requests(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = create_app(Path(tmp))
            client = app.test_client()
            headers = {"Origin": "https://example.invalid", "Sec-Fetch-Site": "cross-site"}

            response = client.post("/api/player/play", headers=headers)

            self.assertEqual(response.status_code, 403)
            self.assertFalse(client.get("/api/status").get_json()["playing"])

    def test_legacy_bulk_stream_endpoint_is_removed(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = create_app(Path(tmp))
            client = app.test_client()
            self.assertEqual(client.get("/api/stream").status_code, 404)

    def test_send_text_requires_token(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = create_app(Path(tmp))
            client = app.test_client()
            response = client.post("/api/send-text", json={"text": "hello"})
            self.assertEqual(response.status_code, 401)

    def test_send_text_queue_is_played_before_generated_stream(self):
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            app = create_app(data_dir)
            client = app.test_client()
            token = json.loads((data_dir / "config.json").read_text(encoding="utf-8"))["localToken"]

            accepted = client.post(
                "/api/send-text",
                json={"source": "market", "kind": "brief", "text": "Injected market note."},
                headers={"Authorization": f"Bearer {token}"},
            )
            self.start_player(client)
            first = client.post("/api/stream/next").get_json()["item"]
            second = client.post("/api/stream/next").get_json()["item"]

            self.assertEqual(accepted.status_code, 200)
            self.assertEqual(first["source"], "market")
            self.assertEqual(first["title"], "brief")
            self.assertEqual(first["text"], "Injected market note.")
            self.assertNotEqual(second["text"], "Injected market note.")

    def test_send_text_redacts_sensitive_payload_before_playback(self):
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            app = create_app(data_dir)
            client = app.test_client()
            token = json.loads((data_dir / "config.json").read_text(encoding="utf-8"))["localToken"]

            client.post(
                "/api/send-text",
                json={"text": "Authorization: Bearer injected-secret"},
                headers={"Authorization": f"Bearer {token}"},
            )
            self.start_player(client)
            item = client.post("/api/stream/next").get_json()["item"]

            self.assertEqual(item["text"], "[REDACTED]")
            self.assertNotIn("injected-secret", item["text"])

    def test_play_pause(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = create_app(Path(tmp))
            client = app.test_client()
            self.assertEqual(client.post("/api/player/play").status_code, 200)
            self.assertTrue(client.post("/api/player/play").get_json()["playing"])
            self.assertFalse(client.post("/api/player/pause").get_json()["playing"])

    def test_stream_next_does_not_advance_when_player_is_paused(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            library = root / "library"
            library.mkdir()
            (library / "story.txt").write_text("Chapter 1\nPaused marker paragraph.", encoding="utf-8")
            app = create_app(root / "data")
            client = app.test_client()
            client.post("/api/config", json={"bookLibraryPath": str(library)})
            book_id = client.post("/api/books/scan").get_json()["books"][0]["id"]
            client.post("/api/player/switch-book", json={"bookId": book_id})
            client.post("/api/player/settings", json={"mode": "reading"})

            response = client.post("/api/stream/next")
            status = client.get("/api/status").get_json()

            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.get_json(), {"item": None, "playing": False})
            self.assertEqual(status["chapterIndex"], 0)
            self.assertEqual(status["paragraphIndex"], 0)

    def test_update_player_settings(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = create_app(Path(tmp))
            client = app.test_client()
            response = client.post("/api/player/settings", json={"mode": "disguise", "speed": "fast", "modelProfile": "novel-heavy"})
            self.assertEqual(response.status_code, 200)
            payload = response.get_json()
            self.assertEqual(payload["mode"], "disguise")
            self.assertEqual(payload["speed"], "fast")
            self.assertEqual(payload["model_profile"], "novel-heavy")
            status = client.get("/api/status").get_json()
            self.assertEqual(status["mode"], "disguise")
            self.assertEqual(status["speed"], "fast")
            self.assertEqual(status["modelProfile"], "novel-heavy")

    def test_config_defaults_to_local_book_library(self):
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            app = create_app(data_dir)
            client = app.test_client()
            payload = client.get("/api/config").get_json()
            self.assertEqual(payload["bookLibraryPath"], str(data_dir / "books"))
            self.assertTrue((data_dir / "books").exists())

    def test_config_exposes_normalized_stream_policy(self):
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            data_dir.mkdir(exist_ok=True)
            (data_dir / "config.json").write_text(
                json.dumps({
                    "streamPolicy": {
                        "reasoningDelayMs": {"high": 777},
                        "typewriterCharsPerSecond": {"high": 177},
                        "modelDisplayNames": {"balanced": "Custom Sol"},
                    }
                }),
                encoding="utf-8",
            )

            payload = create_app(data_dir).test_client().get("/api/config").get_json()

            self.assertEqual(payload["streamPolicy"]["reasoningDelayMs"]["high"], 777)
            self.assertEqual(payload["streamPolicy"]["reasoningDelayMs"]["low"], 3600)
            self.assertEqual(payload["streamPolicy"]["reasoningDelayMs"]["very-high"], 900)
            self.assertEqual(payload["streamPolicy"]["typewriterCharsPerSecond"]["high"], 177)
            self.assertEqual(payload["streamPolicy"]["typewriterCharsPerSecond"]["low"], 100)
            self.assertEqual(payload["streamPolicy"]["typewriterCharsPerSecond"]["very-high"], 220)
            self.assertEqual(payload["streamPolicy"]["modelDisplayNames"]["balanced"], "Custom Sol")
            self.assertEqual(payload["streamPolicy"]["modelDisplayNames"]["spark"], "6.1 Astra")
            self.assertEqual(
                set(payload["streamPolicy"]),
                {"reasoningDelayMs", "typewriterCharsPerSecond", "modelDisplayNames"},
            )
            self.assertNotIn("localToken", payload)

    def test_config_partial_stream_policy_update_preserves_existing_nested_values(self):
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            data_dir.mkdir(exist_ok=True)
            (data_dir / "config.json").write_text(
                json.dumps({"streamPolicy": {"reasoningDelayMs": {"high": 777}}}),
                encoding="utf-8",
            )
            client = create_app(data_dir).test_client()

            response = client.post("/api/config", json={"streamPolicy": {"collectFakeWeight": 1.0}})

            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.get_json()["streamPolicy"]["reasoningDelayMs"]["high"], 777)
            saved = json.loads((data_dir / "config.json").read_text(encoding="utf-8"))
            self.assertEqual(saved["streamPolicy"]["reasoningDelayMs"]["high"], 777)
            self.assertEqual(saved["streamPolicy"]["collectFakeWeight"], 1.0)

    def test_old_speed_values_migrate_to_presentation_modes(self):
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            data_dir.mkdir(exist_ok=True)
            (data_dir / "progress.json").write_text(json.dumps({"speed": "high"}), encoding="utf-8")

            status = create_app(data_dir).test_client().get("/api/status").get_json()

            self.assertEqual(status["speed"], "fast")

    def test_create_app_ignores_unknown_progress_fields(self):
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            data_dir.mkdir(exist_ok=True)
            (data_dir / "progress.json").write_text(
                json.dumps({"playing": True, "legacyField": "old"}),
                encoding="utf-8",
            )

            app = create_app(data_dir)
            status = app.test_client().get("/api/status").get_json()

            self.assertTrue(status["playing"])
            self.assertEqual(status["status"], "ok")

    def test_scan_books_from_configured_library_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            library = root / "library"
            library.mkdir()
            (library / "first.txt").write_text("Chapter 1\nAlpha\nChapter 2\nBeta", encoding="utf-8")
            (library / "second.md").write_text("# Start\nGamma\n# End\nDelta", encoding="utf-8")
            app = create_app(root / "data")
            client = app.test_client()
            client.post("/api/config", json={"bookLibraryPath": str(library)})

            response = client.post("/api/books/scan")

            self.assertEqual(response.status_code, 200)
            books = response.get_json()["books"]
            self.assertEqual([book["title"] for book in books], ["first", "second"])
            self.assertEqual([book["format"] for book in books], [".txt", ".md"])
            self.assertEqual([book["chapterCount"] for book in books], [2, 2])
            self.assertEqual(client.get("/api/books").get_json()["books"], books)

    def test_import_book_copies_file_into_library_and_indexes_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            app = create_app(data_dir)
            client = app.test_client()

            response = client.post(
                "/api/books/import",
                data={"files": (BytesIO("Chapter 1\nImported".encode("utf-8")), "imported.txt")},
                content_type="multipart/form-data",
            )

            self.assertEqual(response.status_code, 200)
            books = response.get_json()["books"]
            self.assertEqual(len(books), 1)
            self.assertEqual(books[0]["title"], "imported")
            self.assertTrue((data_dir / "books" / "imported.txt").exists())

    def test_switch_book_restores_per_book_progress(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            library = root / "library"
            library.mkdir()
            (library / "a.txt").write_text("Chapter 1\nA1\nChapter 2\nA2", encoding="utf-8")
            (library / "b.txt").write_text("Chapter 1\nB1\nChapter 2\nB2\nChapter 3\nB3", encoding="utf-8")
            app = create_app(root / "data")
            client = app.test_client()
            client.post("/api/config", json={"bookLibraryPath": str(library)})
            books = client.post("/api/books/scan").get_json()["books"]
            book_a, book_b = books[0]["id"], books[1]["id"]

            client.post("/api/player/switch-book", json={"bookId": book_a})
            client.post("/api/player/switch-chapter", json={"chapterIndex": 1})
            client.post("/api/player/settings", json={"mode": "reading"})
            client.post("/api/player/play")
            client.post("/api/stream/next")
            client.post("/api/player/switch-book", json={"bookId": book_b})
            client.post("/api/player/switch-chapter", json={"chapterIndex": 2})

            payload = client.post("/api/player/switch-book", json={"bookId": book_a}).get_json()
            status = client.get("/api/status").get_json()

            self.assertEqual(payload["book_id"], book_a)
            self.assertEqual(payload["chapter_index"], 1)
            self.assertEqual(payload["paragraph_index"], 1)
            self.assertEqual(status["bookId"], book_a)
            self.assertEqual(status["chapterIndex"], 1)
            self.assertEqual(status["paragraphIndex"], 1)

    def test_stream_prioritizes_collected_cache_when_weight_is_one(self):
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            store = ConversationStore(data_dir, limit_bytes=1024 * 1024, max_items=500)
            store.save("进度检查", "这是最新收集的工作内容。")
            (data_dir / "config.json").write_text(
                json.dumps({"streamPolicy": {"collectFakeWeight": 1.0}}),
                encoding="utf-8",
            )
            app = create_app(data_dir)
            client = app.test_client()
            client.post("/api/player/settings", json={"mode": "disguise"})
            self.start_player(client)

            response = client.post("/api/stream/next")

            self.assertEqual(response.status_code, 200)
            texts = [response.get_json()["item"]["text"]]
            self.assertIn("这是最新收集的工作内容。", texts)

    def test_stream_next_returns_compact_private_free_work_item(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = create_app(Path(tmp))
            client = app.test_client()
            client.post("/api/player/settings", json={"mode": "disguise"})
            self.start_player(client)

            response = client.post("/api/stream/next")

            self.assertEqual(response.status_code, 200)
            item = response.get_json()["item"]
            self.assertEqual(item["source"], "work")
            self.assertTrue(item["text"] and 180 <= len(item["text"]) <= 420)
            self.assertNotIn("\n", item["text"])
            for forbidden in ["C:\\Users\\", "D:\\", "/Users/", "/home/", "Authorization", "Bearer"]:
                self.assertNotIn(forbidden, item["text"])

    def test_reading_stream_plays_selected_book_chapter(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            library = root / "library"
            library.mkdir()
            (library / "story.txt").write_text(
                "Chapter 1\nFirst chapter line one.\nFirst chapter line two.\n\nChapter 2\nSecond chapter target paragraph.\nAnother second chapter line.",
                encoding="utf-8",
            )
            app = create_app(root / "data")
            client = app.test_client()
            client.post("/api/config", json={"bookLibraryPath": str(library)})
            book_id = client.post("/api/books/scan").get_json()["books"][0]["id"]
            client.post("/api/player/switch-book", json={"bookId": book_id})
            client.post("/api/player/switch-chapter", json={"chapterIndex": 1})
            client.post("/api/player/settings", json={"mode": "reading"})
            self.start_player(client)

            response = client.post("/api/stream/next")

            self.assertEqual(response.status_code, 200)
            items = [response.get_json()["item"]]
            self.assertGreaterEqual(len(items), 1)
            self.assertTrue(all(item["source"] == "book" for item in items))
            self.assertIn("Second chapter target paragraph.", items[0]["text"])
            self.assertNotIn("正在把输入结构统一成稳定的数据契约", "\n".join(item["text"] for item in items))

    def test_mixed_stream_combines_selected_book_and_fake_items(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            library = root / "library"
            library.mkdir()
            (library / "story.txt").write_text(
                "Chapter 1\nBook alpha paragraph.\n\nBook beta paragraph.\n\nBook gamma paragraph.",
                encoding="utf-8",
            )
            app = create_app(root / "data")
            client = app.test_client()
            client.post("/api/config", json={"bookLibraryPath": str(library)})
            book_id = client.post("/api/books/scan").get_json()["books"][0]["id"]
            client.post("/api/player/switch-book", json={"bookId": book_id})
            client.post("/api/player/settings", json={"mode": "mixed", "modelProfile": "balanced"})
            self.start_player(client)

            items = [client.post("/api/stream/next").get_json()["item"] for _ in range(8)]
            sources = {item["source"] for item in items}
            combined = "\n".join(item["text"] for item in items)

            self.assertIn("book", sources)
            self.assertIn("work", sources)
            self.assertIn("Book alpha paragraph.", combined)

    def test_disguise_stream_uses_only_fake_items_even_when_book_selected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            library = root / "library"
            library.mkdir()
            (library / "story.txt").write_text("Chapter 1\nBook-only text should not appear.", encoding="utf-8")
            app = create_app(root / "data")
            client = app.test_client()
            client.post("/api/config", json={"bookLibraryPath": str(library)})
            book_id = client.post("/api/books/scan").get_json()["books"][0]["id"]
            client.post("/api/player/switch-book", json={"bookId": book_id})
            client.post("/api/player/settings", json={"mode": "disguise"})
            self.start_player(client)

            items = [client.post("/api/stream/next").get_json()["item"] for _ in range(8)]
            combined = "\n".join(item["text"] for item in items)

            self.assertTrue(all(item["source"] == "work" for item in items))
            self.assertNotIn("Book-only text should not appear.", combined)

    def test_stream_next_returns_one_item_and_advances_book_progress_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            library = root / "library"
            library.mkdir()
            first = "First marker paragraph."
            second = "Second marker paragraph."
            (library / "story.txt").write_text(
                f"Chapter 1\n{first}\n\n{second}",
                encoding="utf-8",
            )
            app = create_app(root / "data")
            client = app.test_client()
            client.post("/api/config", json={"bookLibraryPath": str(library)})
            book_id = client.post("/api/books/scan").get_json()["books"][0]["id"]
            client.post("/api/player/switch-book", json={"bookId": book_id})
            client.post("/api/player/settings", json={"mode": "reading"})
            self.start_player(client)

            first_response = client.post("/api/stream/next")
            first_status = client.get("/api/status").get_json()
            second_response = client.post("/api/stream/next")
            second_status = client.get("/api/status").get_json()

            self.assertEqual(first_response.status_code, 200)
            self.assertEqual(second_response.status_code, 200)
            first_payload = first_response.get_json()
            second_payload = second_response.get_json()
            self.assertEqual(set(first_payload.keys()), {"item"})
            self.assertEqual(set(second_payload.keys()), {"item"})
            self.assertEqual(first_payload["item"]["source"], "book")
            self.assertIn("First marker", first_payload["item"]["text"])
            self.assertIn("Second marker", first_payload["item"]["text"])
            self.assertEqual(first_status["paragraphIndex"], 1)
            self.assertEqual(second_status["paragraphIndex"], 1)

    def test_stream_next_combines_short_book_paragraphs_into_one_chunk(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            library = root / "library"
            library.mkdir()
            first = "Alpha paragraph should appear alone."
            second = "Beta paragraph should wait for the next tick."
            (library / "story.txt").write_text(f"Chapter 1\n{first}\n\n{second}", encoding="utf-8")
            app = create_app(root / "data")
            client = app.test_client()
            client.post("/api/config", json={"bookLibraryPath": str(library)})
            book_id = client.post("/api/books/scan").get_json()["books"][0]["id"]
            client.post("/api/player/switch-book", json={"bookId": book_id})
            client.post("/api/player/settings", json={"mode": "reading"})
            self.start_player(client)

            first_payload = client.post("/api/stream/next").get_json()
            second_payload = client.post("/api/stream/next").get_json()

            self.assertEqual(first_payload["item"]["source"], "book")
            self.assertIn("Alpha paragraph", first_payload["item"]["text"])
            self.assertIn("Beta paragraph", first_payload["item"]["text"])
            self.assertNotIn("Alpha paragraph", second_payload["item"]["text"])
            self.assertNotIn("Beta paragraph", second_payload["item"]["text"])

    def test_stream_next_splits_long_book_paragraph_into_small_chunks(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            library = root / "library"
            library.mkdir()
            long_paragraph = "Long marker " + ("A" * 1300)
            (library / "story.txt").write_text(f"Chapter 1\n{long_paragraph}", encoding="utf-8")
            app = create_app(root / "data")
            client = app.test_client()
            client.post("/api/config", json={"bookLibraryPath": str(library)})
            book_id = client.post("/api/books/scan").get_json()["books"][0]["id"]
            client.post("/api/player/switch-book", json={"bookId": book_id})
            client.post("/api/player/settings", json={"mode": "reading"})
            self.start_player(client)

            first_payload = client.post("/api/stream/next").get_json()
            first_status = client.get("/api/status").get_json()

            self.assertEqual(first_payload["item"]["source"], "book")
            self.assertIn("Long marker", first_payload["item"]["text"])
            self.assertGreaterEqual(len(first_payload["item"]["text"]), 170)
            self.assertLessEqual(len(first_payload["item"]["text"]), 230)
            self.assertEqual(first_status["paragraphIndex"], 1)

    def test_stream_next_keeps_single_newline_inside_book_chunk(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            library = root / "library"
            library.mkdir()
            (library / "story.txt").write_text("Chapter 1\nLine alpha.\nLine beta.\nLine gamma.", encoding="utf-8")
            app = create_app(root / "data")
            client = app.test_client()
            client.post("/api/config", json={"bookLibraryPath": str(library)})
            book_id = client.post("/api/books/scan").get_json()["books"][0]["id"]
            client.post("/api/player/switch-book", json={"bookId": book_id})
            client.post("/api/player/settings", json={"mode": "reading"})
            self.start_player(client)

            first_payload = client.post("/api/stream/next").get_json()
            status = client.get("/api/status").get_json()

            self.assertIn("Line alpha.", first_payload["item"]["text"])
            self.assertIn("Line beta.", first_payload["item"]["text"])
            self.assertIn("Line gamma.", first_payload["item"]["text"])
            self.assertIn("Line alpha.\nLine beta.", first_payload["item"]["text"])
            self.assertIn("\n", first_payload["item"]["text"])
            self.assertEqual(status["paragraphIndex"], 1)

    def test_model_profile_change_restarts_mixed_ratio(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            library = root / "library"
            library.mkdir()
            book_chunks = "\n\n".join(f"Book {index}. " + ("A" * 900) for index in range(1, 8))
            (library / "story.txt").write_text(f"Chapter 1\n{book_chunks}", encoding="utf-8")
            app = create_app(root / "data")
            client = app.test_client()
            client.post("/api/config", json={"bookLibraryPath": str(library)})
            book_id = client.post("/api/books/scan").get_json()["books"][0]["id"]
            client.post("/api/player/switch-book", json={"bookId": book_id})
            client.post("/api/player/settings", json={"mode": "mixed", "modelProfile": "balanced"})
            self.start_player(client)
            client.post("/api/stream/next")

            client.post("/api/player/settings", json={"modelProfile": "novel-heavy"})
            sources = [client.post("/api/stream/next").get_json()["item"]["source"] for _ in range(20)]

            self.assertGreaterEqual(sources.count("book"), 7)
            self.assertLessEqual(sources.count("book"), 16)

    def test_mixed_source_selection_is_weighted_but_not_fixed_pattern(self):
        sources = [_mixed_source_at("novel-heavy", index) for index in range(40)]
        fixed_pattern = (["book", "book", "book", "work", "work"] * 8)[:40]

        self.assertNotEqual(sources, fixed_pattern)
        self.assertGreaterEqual(sources.count("book"), 12)
        self.assertLessEqual(sources.count("book"), 28)

    def test_mixed_source_selection_accepts_configured_ratios(self):
        ratios = {"balanced": {"fake": 0, "book": 1}}

        sources = [_mixed_source_at("balanced", index, mix_ratios=ratios) for index in range(8)]

        self.assertEqual(sources, ["book"] * 8)

    def test_model_profiles_cover_obvious_fake_density_range(self):
        self.assertEqual(MODEL_PROFILES, tuple(DEFAULT_STREAM_POLICY["modelMixRatios"]))

    def test_books_endpoint_includes_reading_progress(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            library = root / "library"
            library.mkdir()
            (library / "story.txt").write_text(
                "Chapter 1\n" + ("A" * 900) + "\n\nChapter 2\n" + ("B" * 900),
                encoding="utf-8",
            )
            app = create_app(root / "data")
            client = app.test_client()
            client.post("/api/config", json={"bookLibraryPath": str(library)})
            book_id = client.post("/api/books/scan").get_json()["books"][0]["id"]
            client.post("/api/player/switch-book", json={"bookId": book_id})
            client.post("/api/player/settings", json={"mode": "reading"})
            self.start_player(client)
            client.post("/api/stream/next")
            client.post("/api/stream/next")

            book = client.get("/api/books").get_json()["books"][0]

            self.assertEqual(book["progress"]["chapterIndex"], 0)
            self.assertEqual(book["progress"]["paragraphIndex"], 2)
            self.assertGreater(book["progress"]["percent"], 0)
            self.assertLessEqual(book["progress"]["percent"], 100)

    def test_stream_next_skips_empty_book_chapters(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            library = root / "library"
            library.mkdir()
            body = "Body marker " + ("C" * 820)
            (library / "story.txt").write_text(f"Chapter 1\n\nChapter 2\n{body}", encoding="utf-8")
            app = create_app(root / "data")
            client = app.test_client()
            client.post("/api/config", json={"bookLibraryPath": str(library)})
            book_id = client.post("/api/books/scan").get_json()["books"][0]["id"]
            client.post("/api/player/switch-book", json={"bookId": book_id})
            client.post("/api/player/settings", json={"mode": "reading"})
            self.start_player(client)

            response = client.post("/api/stream/next")
            status = client.get("/api/status").get_json()

            self.assertEqual(response.status_code, 200)
            payload = response.get_json()
            self.assertEqual(payload["item"]["source"], "book")
            self.assertIn("Body marker", payload["item"]["text"])
            self.assertEqual(status["chapterIndex"], 1)
            self.assertEqual(status["paragraphIndex"], 1)

    def test_switch_chapter_clamps_to_book_bounds_and_persists_progress(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            library = root / "library"
            library.mkdir()
            (library / "story.txt").write_text(
                "Chapter 1\nFirst.\n\nChapter 2\nSecond.\n\nChapter 3\nThird.",
                encoding="utf-8",
            )
            data_dir = root / "data"
            app = create_app(data_dir)
            client = app.test_client()
            client.post("/api/config", json={"bookLibraryPath": str(library)})
            book_id = client.post("/api/books/scan").get_json()["books"][0]["id"]
            client.post("/api/player/switch-book", json={"bookId": book_id})

            switched = client.post("/api/player/switch-chapter", json={"chapterIndex": 1})
            self.assertEqual(switched.status_code, 200)
            self.assertEqual(switched.get_json()["chapter_index"], 1)
            self.assertEqual(switched.get_json()["paragraph_index"], 0)

            clamped_high = client.post("/api/player/switch-chapter", json={"chapterIndex": 999})
            self.assertEqual(clamped_high.status_code, 200)
            self.assertEqual(clamped_high.get_json()["chapter_index"], 2)

            clamped_low = client.post("/api/player/switch-chapter", json={"chapterIndex": -5})
            self.assertEqual(clamped_low.status_code, 200)
            self.assertEqual(clamped_low.get_json()["chapter_index"], 0)

            saved = json.loads((data_dir / "book-progress.json").read_text(encoding="utf-8"))
            self.assertEqual(saved[book_id], {"chapter_index": 0, "paragraph_index": 0})

    def test_switch_chapter_rejects_non_integer_index(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = create_app(Path(tmp))
            client = app.test_client()

            for invalid in ["1", True, None, {}]:
                response = client.post("/api/player/switch-chapter", json={"chapterIndex": invalid})
                self.assertEqual(response.status_code, 400)


if __name__ == "__main__":
    unittest.main()
