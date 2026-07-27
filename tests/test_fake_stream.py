import unittest

from scripts.loaf_reader.fake_stream import build_fake_pool, sample_fake_items


class FakeStreamTests(unittest.TestCase):
    def test_fake_pool_builds_large_safe_pool_and_samples_from_it(self):
        pool = build_fake_pool(pool_size=200, seed=11)
        sample_a = sample_fake_items(pool, count=50, seed=21)
        sample_b = sample_fake_items(pool, count=50, seed=22)

        self.assertEqual(len(pool), 200)
        self.assertEqual(len(sample_a), 50)
        self.assertEqual(len(sample_b), 50)
        self.assertNotEqual([item["text"] for item in sample_a], [item["text"] for item in sample_b])
        self.assertTrue(all(item["source"] == "work" for item in sample_a))
        self.assertTrue(all("\n" not in item["text"] for item in pool))
        self.assertTrue(all(item["text"] and 180 <= len(item["text"]) <= 420 for item in sample_a))
        self.assertTrue(all("\n" not in item["text"] for item in sample_a))
        combined = "\n".join(item["text"] for item in sample_a + sample_b)
        self.assertIn("O(", combined)
        for forbidden in ["C:\\Users\\", "D:\\", "/Users/", "/home/", "Authorization", "Bearer"]:
            self.assertNotIn(forbidden, combined)


if __name__ == "__main__":
    unittest.main()
