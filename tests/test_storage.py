import os
import tempfile
import unittest
from pathlib import Path

from scripts.loaf_reader.config import DEFAULT_CONFIG, ensure_data_dirs, get_data_dir, normalize_config
from scripts.loaf_reader.security import redact_sensitive
from scripts.loaf_reader.storage import ConversationStore, read_json, write_json


class ConfigTests(unittest.TestCase):
    def test_get_data_dir_uses_override(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = get_data_dir({"CODEX_LOAF_READER_HOME": tmp})
            self.assertEqual(result, Path(tmp))

    def test_ensure_data_dirs_creates_required_folders(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "data"
            ensure_data_dirs(root)
            self.assertTrue((root / "conversations").is_dir())
            self.assertTrue((root / "logs").is_dir())

    def test_default_config_omits_deprecated_or_frontend_owned_settings(self):
        self.assertEqual(DEFAULT_CONFIG["conversationCacheLimitBytes"], 20 * 1024 * 1024)
        self.assertEqual(DEFAULT_CONFIG["conversationMaxItems"], 500)
        for key in ["idleExitSeconds", "themeMode", "languageMode", "bookPaths"]:
            self.assertNotIn(key, DEFAULT_CONFIG)

    def test_stream_policy_deep_merges_and_normalizes_invalid_values(self):
        config = normalize_config({
            "streamPolicy": {
                "reasoningDelayMs": {"high": 900, "medium": -1},
                "typewriterCharsPerSecond": {"high": 177, "medium": 0},
                "collectFakeWeight": 4,
                "collectPoolMaxItems": 0,
                "modelMixRatios": {"balanced": {"fake": 0, "book": 0}},
                "modelDisplayNames": {"balanced": "  Custom Sol  ", "spark": ""},
            }
        })

        policy = config["streamPolicy"]
        self.assertEqual(policy["reasoningDelayMs"]["high"], 900)
        self.assertEqual(policy["reasoningDelayMs"]["medium"], 2400)
        self.assertEqual(policy["reasoningDelayMs"]["low"], 3600)
        self.assertEqual(policy["typewriterCharsPerSecond"]["high"], 177)
        self.assertEqual(policy["typewriterCharsPerSecond"]["medium"], 140)
        self.assertEqual(policy["typewriterCharsPerSecond"]["low"], 100)
        self.assertEqual(policy["typewriterCharsPerSecond"]["very-high"], 220)
        self.assertEqual(policy["collectFakeWeight"], 0.7)
        self.assertEqual(policy["collectPoolMaxItems"], 50)
        self.assertEqual(policy["modelMixRatios"]["balanced"], {"fake": 3, "book": 2})
        self.assertEqual(policy["modelDisplayNames"]["balanced"], "Custom Sol")
        self.assertEqual(policy["modelDisplayNames"]["spark"], "6.1 Astra")
        self.assertEqual(
            DEFAULT_CONFIG["streamPolicy"]["modelDisplayNames"],
            {
                "balanced": "6.2 Sol",
                "work-heavy": "6.2 Astra",
                "novel-heavy": "6.1 Sol",
                "spark": "6.1 Astra",
            },
        )

    def test_old_config_speed_values_migrate_to_presentation_modes(self):
        self.assertEqual(normalize_config({"speed": "low"})["speed"], "normal")
        self.assertEqual(normalize_config({"speed": "medium"})["speed"], "normal")
        self.assertEqual(normalize_config({"speed": "high"})["speed"], "fast")
        self.assertEqual(normalize_config({"speed": "very-high"})["speed"], "fast")

    def test_deprecated_settings_are_discarded(self):
        deprecated = {
            "idleExitSeconds": 90,
            "themeMode": "follow-codex",
            "languageMode": "follow-codex",
            "bookPaths": ["legacy"],
        }
        config = normalize_config(deprecated)
        for key in deprecated:
            self.assertNotIn(key, config)

    def test_old_default_reasoning_delays_migrate_without_overwriting_custom_values(self):
        old_defaults = {"low": 5200, "medium": 3600, "high": 2400, "very-high": 1600}
        migrated = normalize_config({"streamPolicy": {"reasoningDelayMs": old_defaults}})
        self.assertEqual(
            migrated["streamPolicy"]["reasoningDelayMs"],
            {"low": 3600, "medium": 2400, "high": 1500, "very-high": 900},
        )

        custom = dict(old_defaults, high=2399)
        preserved = normalize_config({"streamPolicy": {"reasoningDelayMs": custom}})
        self.assertEqual(preserved["streamPolicy"]["reasoningDelayMs"], custom)

class StorageTests(unittest.TestCase):
    def test_json_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.json"
            write_json(path, {"a": 1})
            self.assertEqual(read_json(path, {}), {"a": 1})

    def test_read_json_accepts_utf8_bom(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "session.json"
            path.write_bytes(b"\xef\xbb\xbf{\"url\":\"http://127.0.0.1:8765/\"}")
            self.assertEqual(read_json(path, {})["url"], "http://127.0.0.1:8765/")

    def test_read_json_returns_default_for_corrupt_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "progress.json"
            path.write_text("{\"playing\": true", encoding="utf-8")
            self.assertEqual(read_json(path, {"playing": False}), {"playing": False})

    def test_redact_sensitive_values(self):
        text = "Authorization: Bearer abcdef123456\nOPENAI_API_KEY=sk-test-secret"
        redacted = redact_sensitive(text)
        self.assertNotIn("abcdef123456", redacted)
        self.assertNotIn("sk-test-secret", redacted)
        self.assertIn("[REDACTED]", redacted)

    def test_conversation_store_enforces_count(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ensure_data_dirs(root)
            store = ConversationStore(root, limit_bytes=1024 * 1024, max_items=2)
            store.save("one", "alpha")
            store.save("two", "beta")
            store.save("three", "gamma")
            files = sorted((root / "conversations").glob("*.json"))
            self.assertEqual(len(files), 2)
            self.assertFalse(any("one" in item.name for item in files))

    def test_conversation_store_enforces_size_even_when_count_allows_more(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ensure_data_dirs(root)
            store = ConversationStore(root, limit_bytes=450, max_items=500)
            store.save("one", "a" * 200)
            store.save("two", "b" * 200)
            store.save("three", "c" * 200)
            files = sorted((root / "conversations").glob("*.json"))
            self.assertLess(len(files), 3)
            self.assertLessEqual(sum(path.stat().st_size for path in files), 450)


if __name__ == "__main__":
    unittest.main()
