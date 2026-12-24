"""Exercise the server backup boundary with fictional books only."""
import base64
import hashlib
import sqlite3
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from src import app, receipts, tenancy


class ReceiptBackup(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        fast = patch.dict(tenancy.SCRYPT, n=2)
        fast.start()
        self.addCleanup(fast.stop)
        self.store = tenancy.Store(self.root / "data", self.root / "copies")
        user = dict(name="Test Owner", email="owner@example.com")
        user["id"] = self.store.register(user["email"], user["name"], "Fictional books only")
        self.user = user
        self.company = self.store.create_company(user, "Fictional Prairie Orchard")
        self.folder = self.store.backup_dir / self.company
        self.content = b"%PDF-1.4\nFictional invoice\n%%EOF"
        self.digest = hashlib.sha256(self.content).hexdigest()
        with closing(self.store.books(self.company, user, "/fixture")) as db, db:
            key = app.post(db, "2026-01-03", "Test sale", "sale-1", {"1100": 24000, "4000": -24000})
            db.execute("""INSERT INTO documents(id,kind,number,party,due,total)
                          VALUES(?,'invoice','LAB-1','Prairie Kite','2026-02-01',24000)""", (key,))
            receipts.save(db, dict(document=key, name="Test.pdf",
                                   data=base64.b64encode(self.content).decode()), app.field)

    def test_interrupted_copy_is_not_published_and_next_daily_recovers(self):
        with patch.object(receipts, "copy_missing", side_effect=OSError("simulated interruption")):
            failures = self.store.back_up_due()
        self.assertEqual([key for key, _ in failures], [self.company])
        self.assertEqual(self.store.backups(self.company), [])
        self.assertFalse(list(self.folder.glob("*.partial")))
        self.assertEqual(self.store.back_up_due(), [])
        self.assertEqual([b["kind"] for b in self.store.backups(self.company)], ["daily"])
        fresh = tenancy.Store(self.root / "recovered", self.store.backup_dir)
        self.assertEqual(fresh.recover(), [])
        path = fresh.books_dir / f"{self.company}.sqlite3"
        with closing(sqlite3.connect(path)) as db:
            tenancy.verify(db)
            self.assertEqual(db.execute("SELECT total FROM documents").fetchall(), [(24000,)])
            self.assertEqual(db.execute("SELECT hash FROM receipts").fetchall(), [(self.digest,)])
        self.assertEqual((receipts.folder(path) / self.digest).read_bytes(), self.content)

    def test_missing_file_prevents_manual_snapshot(self):
        with patch.object(receipts, "copy_missing", return_value=None):
            with self.assertRaisesRegex(ValueError, "could not be backed up"):
                self.store.back_up(self.company, "manual")
        self.assertEqual(self.store.backups(self.company), [])

    def test_same_size_corrupt_file_blocks_safety_snapshot(self):
        self.folder.mkdir()
        receipts.write(self.folder / "files", self.digest, b"x" * len(self.content))
        place = f"{self.company}/files/{self.digest}"
        with self.assertRaisesRegex(ValueError, f"In the backup folder, Test.pdf, attached to invoice LAB-1, .* can delete {place}"):
            self.store.back_up(self.company, "safety")
        self.assertEqual(self.store.backups(self.company), [])
        # What the message says to do works.
        (self.store.backup_dir / place).unlink()
        self.store.back_up(self.company, "safety")
        self.assertEqual((self.store.backup_dir / place).read_bytes(), self.content)

    def test_repairing_a_corrupt_source_allows_retry(self):
        live = receipts.folder(self.store.books_dir / f"{self.company}.sqlite3") / self.digest
        live.write_bytes(b"x" * len(self.content))
        with self.assertRaisesRegex(ValueError, "could not be backed up"):
            self.store.back_up(self.company)
        self.assertEqual(self.store.backups(self.company), [])
        live.write_bytes(self.content)
        self.store.back_up(self.company)
        self.assertEqual((self.folder / "files" / self.digest).read_bytes(), self.content)

    def test_attaching_a_lost_or_damaged_file_again_repairs_it(self):
        live = receipts.folder(self.store.books_dir / f"{self.company}.sqlite3") / self.digest
        for ruin in (live.unlink, lambda: live.write_bytes(b"x" * len(self.content))):
            ruin()
            with self.assertRaisesRegex(ValueError, "^Test.pdf, attached to invoice LAB-1, is missing or damaged, .* Remove the file from the invoice"):
                self.store.back_up(self.company)
            with closing(self.store.books(self.company, self.user, "/receipts")) as db, db:
                [row] = receipts.rows(db)
                receipts.save(db, dict(remove=row["id"]), app.field)
                receipts.save(db, dict(document=row["document"], name=row["name"],
                                       data=base64.b64encode(self.content).decode()), app.field)
            self.assertEqual(live.read_bytes(), self.content)
        self.store.back_up(self.company)

    def test_a_failed_automatic_backup_is_remembered_until_one_works(self):
        live = receipts.folder(self.store.books_dir / f"{self.company}.sqlite3") / self.digest
        live.unlink()
        self.assertEqual(len(self.store.back_up_due()), 1)
        self.assertIn("attached to invoice LAB-1", self.store.backup_errors[self.company])
        with patch.object(self.store, "back_up", side_effect=PermissionError(13, "Permission denied", "/srv/private")):
            self.store.back_up_due()
        self.assertNotIn("private", self.store.backup_errors[self.company])
        live.write_bytes(self.content)
        self.assertEqual(self.store.back_up_due(), [])
        self.assertEqual(self.store.backup_errors, {})

    def test_recovery_rejects_a_damaged_backup_before_installing_books(self):
        self.assertEqual(self.store.back_up_due(), [])
        saved = self.folder / "files" / self.digest
        saved.write_bytes(b"x" * len(self.content))
        fresh = tenancy.Store(self.root / "recovered", self.store.backup_dir)
        with self.assertRaisesRegex(ValueError, f"nothing was restored.* as {self.company}/files/{self.digest} and retry"):
            fresh.recover()
        self.assertFalse((fresh.books_dir / f"{self.company}.sqlite3").exists())
        saved.write_bytes(self.content)
        self.assertEqual(fresh.recover(), [])

    def test_restore_repairs_corrupt_live_receipt_from_verified_backup(self):
        name = self.store.back_up(self.company, "manual")
        live = receipts.folder(self.store.books_dir / f"{self.company}.sqlite3") / self.digest
        live.write_bytes(b"x" * len(self.content))
        self.store.restore(self.company, self.user, name)
        self.assertEqual(live.read_bytes(), self.content)
        self.assertEqual((self.folder / "files" / self.digest).read_bytes(), self.content)

    def test_restore_does_not_replace_live_receipt_with_corrupt_backup(self):
        name = self.store.back_up(self.company, "manual")
        books = self.store.books_dir / f"{self.company}.sqlite3"
        # Only the old snapshot references this file, so the safety copy can succeed.
        with closing(self.store.books(self.company, self.user, "/fixture")) as db, db:
            db.execute("DELETE FROM receipts")
        live = receipts.folder(books) / self.digest
        live.write_bytes(b"damaged live file")
        (self.folder / "files" / self.digest).write_bytes(b"x" * len(self.content))
        with self.assertRaisesRegex(ValueError, "nothing was restored"):
            self.store.restore(self.company, self.user, name)
        self.assertEqual(live.read_bytes(), b"damaged live file")
        with closing(sqlite3.connect(books)) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM receipts").fetchone()[0], 0)

    def test_restore_leaves_live_books_intact_if_an_old_attachment_is_missing(self):
        name = self.store.back_up(self.company)
        live = self.store.books_dir / f"{self.company}.sqlite3"
        with closing(self.store.books(self.company, self.user, "/fixture")) as db, db:
            db.execute("DELETE FROM receipts")
        (receipts.folder(live) / self.digest).unlink()
        (self.folder / "files" / self.digest).unlink()
        with self.assertRaisesRegex(ValueError, "nothing was restored"):
            self.store.restore(self.company, self.user, name)
        with closing(sqlite3.connect(live)) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM receipts").fetchone()[0], 0)
