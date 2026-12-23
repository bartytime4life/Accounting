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
        user = dict(name="Test Owner", email="owner@example.invalid")
        user["id"] = self.store.register(user["email"], user["name"], "Fictional books only")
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
            with self.assertRaises(FileNotFoundError):
                self.store.back_up(self.company, "manual")
        self.assertEqual(self.store.backups(self.company), [])

    def test_same_size_corrupt_file_blocks_safety_snapshot(self):
        self.folder.mkdir()
        receipts.write(self.folder / "files", self.digest, b"x" * len(self.content))
        with self.assertRaisesRegex(ValueError, "Receipt failed verification"):
            self.store.back_up(self.company, "safety")
        self.assertEqual(self.store.backups(self.company), [])
