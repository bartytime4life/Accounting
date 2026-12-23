"""The repository is a clean copy for any business: no real people, books or keys."""
import re
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EMAIL = re.compile(r"[\w.%+-]+@((?:[\w-]+\.)+[A-Za-z]{2,})")
# Made-up addresses in examples and tests, and the user name in SSH addresses.
MADE_UP = {"example.com", "ledger.example.com", "your-domain.com", "acme.com", "birch.com", "b.com", "d.com", "y.com", "github.com"}
BOOKS = {".sqlite3", ".sqlite", ".db", ".qfx", ".qbo", ".ofx", ".zip", ".pem", ".key", ".log"}
SECRET = re.compile(r"^(\w*(?:PASSWORD|SECRET|KEY|_ID|_USER))=(.*)$", re.M)


def tracked():
    try:
        found = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True).stdout
    except (OSError, subprocess.CalledProcessError):
        raise unittest.SkipTest("needs a git copy of the repository")
    return [ROOT / name for name in found.decode().split("\0") if name and (ROOT / name).is_file()]


class PrivateTest(unittest.TestCase):
    def test_no_real_email_addresses(self):
        for path in tracked():
            for match in EMAIL.finditer(path.read_text("utf-8", errors="ignore")):
                with self.subTest(file=path.name):
                    # The address stays out of the message, because test logs can be public.
                    self.assertIn(match[1].lower(), MADE_UP, "Use an example.com address instead.")

    def test_no_books_bank_files_or_settings(self):
        for path in tracked():
            with self.subTest(file=path.name):
                self.assertNotIn(path.suffix.lower(), BOOKS)
                self.assertFalse(path.name == ".env" or path.name in ("settings.env", "connections.env"))
        self.assertEqual([p.name for p in tracked() if p.parent == ROOT / "data"], [".gitkeep"])

    def test_example_settings_have_no_keys(self):
        examples = [p for p in tracked() if p.name.endswith(".env.example")]
        self.assertTrue(examples)
        for path in examples:
            for name, value in SECRET.findall(path.read_text("utf-8")):
                with self.subTest(file=path.name, setting=name):
                    self.assertEqual(value.strip(), "")


if __name__ == "__main__":
    unittest.main()
