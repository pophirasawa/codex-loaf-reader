import json
import os
import random
import tempfile
import unittest
from pathlib import Path

from scripts.loaf_reader.collected_stream import choose_fake_item, load_collected_items


class CollectedStreamTests(unittest.TestCase):
    def test_load_collected_items_keeps_latest_valid_records(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            conversations = root / "conversations"
            conversations.mkdir()
            records = [
                ("old.json", {"title": "old", "text": "old"}, 1),
                ("new-1.json", {"title": "new-1", "text": "new-1"}, 2),
                ("broken.json", "{", 3),
                ("empty.json", {"title": "empty", "text": ""}, 4),
                ("new-2.json", {"title": "new-2", "text": "new-2"}, 5),
            ]
            for name, payload, modified in records:
                path = conversations / name
                if isinstance(payload, str):
                    path.write_text(payload, encoding="utf-8")
                else:
                    path.write_text(json.dumps(payload), encoding="utf-8")
                os.utime(path, (modified, modified))

            items = load_collected_items(root, limit=2)

            self.assertEqual([item["text"] for item in items], ["new-2", "new-1"])

    def test_choose_fake_item_honors_zero_and_one_weights(self):
        defaults = [{"source": "work", "title": "default", "text": "default"}]
        collected = [{"source": "work", "title": "collected", "text": "collected"}]

        self.assertEqual(choose_fake_item(defaults, collected, 1.0, random.Random(1))["text"], "collected")
        self.assertEqual(choose_fake_item(defaults, collected, 0.0, random.Random(1))["text"], "default")

    def test_choose_fake_item_falls_back_when_collected_pool_is_empty(self):
        defaults = [{"source": "work", "title": "default", "text": "default"}]

        selected = choose_fake_item(defaults, [], 1.0, random.Random(1))

        self.assertEqual(selected["text"], "default")


if __name__ == "__main__":
    unittest.main()
