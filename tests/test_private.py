"""The repository is a clean copy for any business: no real people, books or keys."""
import hashlib
import re
import zipfile
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EMAIL = re.compile(r"[\w.%+-]+@((?:[\w-]+\.)+[A-Za-z]{2,})")
# Made-up addresses in examples and tests, and the user name in SSH addresses.
MADE_UP = {"example.com", "ledger.example.com", "your-domain.com", "acme.com", "birch.com", "b.com", "d.com", "y.com", "github.com"}
# Pictures are read for what they say about themselves. Their dots could spell anything.
PICTURES = {".webp", ".jpg", ".png"}
# These are squeezed, so what looks like an address in them is chance.
SQUEEZED = {".pdf", ".woff2"}
BOOKS = {".sqlite3", ".sqlite", ".db", ".qfx", ".qbo", ".ofx", ".zip", ".pem", ".key", ".log"}
SECRET = re.compile(r"^(\w*(?:PASSWORD|SECRET|KEY|_ID|_USER))=(.*)$", re.M)


def tracked():
    try:
        found = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True).stdout
    except (OSError, subprocess.CalledProcessError):
        raise unittest.SkipTest("needs a git copy of the repository")
    return [ROOT / name for name in found.decode().split("\0") if name and (ROOT / name).is_file()]


def parts(path):
    """What a picture is made of. Cameras and editors add parts that can name a person, a place or a device."""
    data, found = path.read_bytes(), []
    if path.suffix == ".webp":
        at = 12
        while at < len(data):
            size = int.from_bytes(data[at + 4:at + 8], "little")
            found.append(data[at:at + 4].decode("latin-1").strip())
            at += 8 + size + size % 2
    elif path.suffix == ".png":
        at = 8
        while at < len(data):
            found.append(data[at + 4:at + 8].decode("latin-1"))
            at += 12 + int.from_bytes(data[at:at + 4], "big")
    else:
        at = 2
        while data[at + 1] != 0xDA:  # The picture itself starts here.
            found.append(f"{data[at + 1]:X}")
            at += 2 + int.from_bytes(data[at + 2:at + 4], "big")
    return set(found)


class PrivateTest(unittest.TestCase):
    def test_pictures_say_nothing_about_who_made_them(self):
        plain = {".webp": {"VP8", "VP8L", "VP8X", "ALPH", "ANIM", "ANMF"}, ".png": {"IHDR", "PLTE", "tRNS", "IDAT", "IEND"},
                 ".jpg": {"E0", "DB", "C0", "C2", "C4", "DD"}}
        for path in tracked():
            if path.suffix in PICTURES:
                with self.subTest(file=path.name):
                    self.assertLessEqual(parts(path), plain[path.suffix], "Save it without its details.")

    def test_documents_name_no_author(self):
        for path in tracked():
            if path.suffix == ".pdf":
                with self.subTest(file=path.name):
                    self.assertNotIn(b"/Author", path.read_bytes())

    def test_no_real_email_addresses(self):
        for path in tracked():
            # check_installer scans every decompressed source file.
            if path == ROOT / "CentralStorage.zip" or path.suffix in PICTURES | SQUEEZED:
                continue
            for match in EMAIL.finditer(path.read_text("utf-8", errors="ignore")):
                with self.subTest(file=path.name):
                    # The address stays out of the message, because test logs can be public.
                    self.assertIn(match[1].lower(), MADE_UP, "Use an example.com address instead.")

    def test_no_books_bank_files_or_settings(self):
        for path in tracked():
            with self.subTest(file=path.name):
                if path == ROOT / "CentralStorage.zip":
                    self.check_installer(path)
                    continue
                self.assertNotIn(path.suffix.lower(), BOOKS)
                self.assertFalse(path.name == ".env" or path.name in ("settings.env", "connections.env"))
        self.assertEqual([p.name for p in tracked() if p.parent == ROOT / "data"], [".gitkeep"])

    def check_installer(self, path):
        # Only the reviewed, source-only installer is permitted. Recheck on bundle updates.
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        self.assertEqual(digest, "5c61291169055ca2c446c3f8d380cbb9d01998840d64a17279ce9839bf4ffdbe")
        self.assertIn(f"$hash = '{digest}'", (ROOT / "Install-Backup.ps1").read_text("utf-8"))
        with zipfile.ZipFile(path) as archive:
            self.assertCountEqual(archive.namelist(), [
                "Install.cmd", "Launch.cmd", "Schedule.ps1", "Ensure-Python.ps1", "Ensure-Node.ps1",
                "Central.pyw", "live.py", "backup.py", "README.md", "integrate.py", "app-backup.mjs",
                "suite_drafts.py", "draft_verify.py", "draft_history.py", "Draft-Alert.ps1",
                "central-backup.cjs", "central_backup.py", "central_state.py", "Central-Tasks.ps1", "local_qwen.py",
            ])
            for name in archive.namelist():
                text = archive.read(name).decode("utf-8")
                self.assertNotIn(chr(0), text)
                for match in EMAIL.finditer(text):
                    self.assertIn(match[1].lower(), MADE_UP, "Use an example.com address instead.")
                self.assertFalse(any(value.strip() for _, value in SECRET.findall(text)))

    def test_example_settings_have_no_keys(self):
        examples = [p for p in tracked() if p.name.endswith(".env.example")]
        self.assertTrue(examples)
        for path in examples:
            for name, value in SECRET.findall(path.read_text("utf-8")):
                with self.subTest(file=path.name, setting=name):
                    self.assertEqual(value.strip(), "")


if __name__ == "__main__":
    unittest.main()
