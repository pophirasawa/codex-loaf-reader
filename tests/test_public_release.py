import unittest
from pathlib import Path

from scripts.check_public_release import scan_text


class PublicReleaseTests(unittest.TestCase):
    def test_safe_public_text_passes(self):
        text = "Use a local data directory and keep credentials out of source control."
        self.assertEqual(scan_text(Path("README.md"), text), [])

    def test_windows_profile_path_is_rejected(self):
        text = "C:" + "\\Users\\" + "PrivateName\\project"
        issues = scan_text(Path("notes.md"), text)
        self.assertTrue(any("Windows user-profile path" in issue for issue in issues))

    def test_email_is_rejected(self):
        text = "person" + "@" + "example.test"
        issues = scan_text(Path("notes.md"), text)
        self.assertTrue(any("email address" in issue for issue in issues))

    def test_private_key_header_is_rejected(self):
        text = "-----BEGIN " + "PRIVATE KEY-----"
        issues = scan_text(Path("secret.txt"), text)
        self.assertTrue(any("private key" in issue for issue in issues))


if __name__ == "__main__":
    unittest.main()
