"""Exercise the server backup boundary with fictional books only."""
import base64
import hashlib
import sqlite3
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from src import app, online, receipts, tenancy
from tests.test_online import Browser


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

    def warning(self):
        return self.store.backup_warning(self.company)

    def test_a_damaged_backup_copy_is_named_and_kept_until_deleted(self):
        self.folder.mkdir()
        receipts.write(self.folder / "files", self.digest, b"x" * len(self.content))
        place = f"{self.company}/files/{self.digest}"
        self.store.back_up(self.company, "safety")
        self.assertRegex(self.warning(), f"^Test.pdf, attached to invoice LAB-1, is fine here, .* can delete {place}")
        self.assertEqual((self.store.backup_dir / place).read_bytes(), b"x" * len(self.content))
        # What the message says to do works.
        (self.store.backup_dir / place).unlink()
        self.assertEqual(self.store.back_up_due(), [])
        self.assertIsNone(self.warning())
        self.assertEqual((self.store.backup_dir / place).read_bytes(), self.content)

    def test_books_are_backed_up_without_a_damaged_file_and_it_follows_once_repaired(self):
        live = receipts.folder(self.store.books_dir / f"{self.company}.sqlite3") / self.digest
        live.write_bytes(b"x" * len(self.content))
        for _ in range(2):  # The second time nothing is due, and it still says so.
            [(company, problem)] = self.store.back_up_due()
            self.assertEqual(company, self.company)
            self.assertIn("Test.pdf, attached to invoice LAB-1, is missing or damaged. Remove the file from the invoice", str(problem))
        self.assertEqual(self.store.backup_errors, {})
        [backup] = self.store.backups(self.company)
        self.assertFalse((self.folder / "files" / self.digest).exists())
        # Another process, such as the site beside the nightly command, sees it too.
        self.assertEqual(tenancy.Store(self.store.root, self.store.backup_dir).backup_warning(self.company), self.warning())
        live.write_bytes(self.content)
        self.assertEqual(self.store.back_up_due(), [])
        self.assertIsNone(self.warning())
        self.assertEqual(self.store.backups(self.company), [backup])
        self.assertEqual((self.folder / "files" / self.digest).read_bytes(), self.content)

    def test_attaching_a_lost_or_damaged_file_again_repairs_it(self):
        live = receipts.folder(self.store.books_dir / f"{self.company}.sqlite3") / self.digest
        for ruin in (live.unlink, lambda: live.write_bytes(b"x" * len(self.content))):
            ruin()
            self.store.back_up(self.company)
            self.assertRegex(self.warning(), "^Test.pdf, attached to invoice LAB-1, is missing or damaged. Remove the file from the invoice")
            with closing(self.store.books(self.company, self.user, "/receipts")) as db, db:
                [row] = receipts.rows(db)
                receipts.save(db, dict(remove=row["id"]), app.field)
                receipts.save(db, dict(document=row["document"], name=row["name"],
                                       data=base64.b64encode(self.content).decode()), app.field)
            self.assertEqual(live.read_bytes(), self.content)
            self.store.back_up(self.company)
            self.assertIsNone(self.warning())
            (self.folder / "files" / self.digest).unlink()

    def test_a_failed_automatic_backup_is_remembered_until_one_works(self):
        with patch.object(self.store, "back_up", side_effect=ValueError("The books contain an unbalanced entry.")):
            self.assertEqual(len(self.store.back_up_due()), 1)
        self.assertIn("unbalanced", self.store.backup_errors[self.company])
        with patch.object(self.store, "back_up", side_effect=PermissionError(13, "Permission denied", "/srv/private")):
            self.store.back_up_due()
        self.assertNotIn("private", self.store.backup_errors[self.company])
        self.assertEqual(self.store.back_up_due(), [])
        self.assertEqual(self.store.backup_errors, {})

    def second_company(self):
        other = self.store.create_company(self.user, "Fictional Lantern Works")
        with closing(self.store.books(other, self.user, "/fixture")) as db, db:
            app.post(db, "2026-01-04", "Other sale", "sale-2", {"1100": 500, "4000": -500})
        return other

    def memos(self, store, company):
        with closing(sqlite3.connect(store.books_dir / f"{company}.sqlite3")) as db:
            tenancy.verify(db)
            return [r[0] for r in db.execute("SELECT memo FROM journal ORDER BY id")]

    def test_recovery_lists_a_damaged_or_missing_file_and_brings_back_the_rest(self):
        other, good = self.second_company(), b"%PDF-1.4\nAnother\n%%EOF"
        with closing(self.store.books(self.company, self.user, "/fixture")) as db, db:
            receipts.save(db, dict(document=1, name="Good.pdf", data=base64.b64encode(good).decode()), app.field)
        self.assertEqual(self.store.back_up_due(), [])
        saved = self.folder / "files" / self.digest
        for number, ruin in enumerate((lambda: saved.write_bytes(b"x" * len(self.content)), saved.unlink)):
            ruin()
            before = {p: p.read_bytes() for p in self.store.backup_dir.rglob("*") if p.is_file()}
            fresh = tenancy.Store(self.root / f"recovered-{number}", self.store.backup_dir)
            [problem] = fresh.recover()
            self.assertRegex(problem, "^Fictional Prairie Orchard: Test.pdf, attached to invoice LAB-1, is missing or damaged")
            self.assertIn(f"{self.company}/files/{self.digest}", problem)
            self.assertEqual((fresh.root / tenancy.REPORT).read_text(encoding="utf-8"), problem + "\n")
            self.assertEqual((self.memos(fresh, self.company), self.memos(fresh, other)), (["Test sale"], ["Other sale"]))
            files = receipts.folder(fresh.books_dir / f"{self.company}.sqlite3")
            self.assertEqual([p.read_bytes() for p in files.iterdir()], [good])
            self.assertTrue(fresh.login(self.user["email"], "Fictional books only"))
            self.assertEqual({p: p.read_bytes() for p in self.store.backup_dir.rglob("*") if p.is_file()}, before)
        # The books still list the file, so its owner is told until it is put right as the guide says.
        self.assertIn("Test.pdf, attached to invoice LAB-1", fresh.backup_warning(self.company))
        fresh.back_up(self.company)
        self.assertIn("Test.pdf, attached to invoice LAB-1", fresh.backup_warning(self.company))
        (files / self.digest).write_bytes(self.content)
        self.assertEqual(fresh.back_up_due(), [])
        self.assertIsNone(fresh.backup_warning(self.company))
        self.assertEqual(saved.read_bytes(), self.content)

    def test_a_damaged_file_on_two_invoices_is_listed_for_both(self):
        with closing(self.store.books(self.company, self.user, "/fixture")) as db, db:
            key = app.post(db, "2026-01-05", "Second", "sale-3", {"1100": 100, "4000": -100})
            db.execute("INSERT INTO documents(id,kind,number,party,due,total) VALUES(?,'invoice','LAB-2','Prairie Kite','2026-02-01',100)", (key,))
            receipts.save(db, dict(document=key, name="Same.pdf", data=base64.b64encode(self.content).decode()), app.field)
        self.store.back_up_due()
        (self.folder / "files" / self.digest).unlink()
        problems = tenancy.Store(self.root / "recovered", self.store.backup_dir).recover()
        self.assertEqual([("LAB-1" in p, "LAB-2" in p) for p in problems], [(True, False), (False, True)])

    def test_recovery_uses_an_older_backup_when_the_newest_books_are_damaged(self):
        other = self.second_company()
        self.assertEqual(self.store.back_up_due(), [])
        with closing(self.store.books(self.company, self.user, "/fixture")) as db, db:
            app.post(db, "2026-01-06", "Later sale", "sale-4", {"1100": 100, "4000": -100})
        newest = self.folder / self.store.back_up(self.company, "manual")
        for number, content in enumerate((b"not a database" * 1000, b"")):
            newest.write_bytes(content)
            fresh = tenancy.Store(self.root / f"recovered-{number}", self.store.backup_dir)
            [problem] = fresh.recover()
            self.assertIn(f"{self.company}/{newest.name}, is damaged, so the books are as they were on", problem)
            self.assertEqual((self.memos(fresh, self.company), self.memos(fresh, other)), (["Test sale"], ["Other sale"]))
        for backup in self.folder.glob("*.sqlite3"):
            backup.write_bytes(b"")
        fresh = tenancy.Store(self.root / "none", self.store.backup_dir)
        [problem] = fresh.recover()
        self.assertIn("will start empty", problem)
        self.assertEqual(self.memos(fresh, other), ["Other sale"])

    def test_recovery_leaves_a_damaged_list_of_people_to_a_person(self):
        self.store.back_up_due()
        self.store.back_up_directory(age=0)
        newest = max((self.store.backup_dir / "directory").iterdir())
        newest.write_bytes(b"")
        fresh = tenancy.Store(self.root / "recovered", self.store.backup_dir)
        with self.assertRaisesRegex(ValueError, f"{newest.name} in the backup folder, is damaged, so nothing was recovered"):
            fresh.recover()
        self.assertEqual(list(fresh.books_dir.iterdir()), [])
        newest.rename(self.root / "aside")
        self.assertEqual(fresh.recover(), [])

    def test_a_full_disk_still_stops_recovery(self):
        self.store.back_up_due()
        fresh = tenancy.Store(self.root / "recovered", self.store.backup_dir)
        with patch.object(receipts, "write", side_effect=OSError(28, "No space left on device")), self.assertRaises(OSError):
            fresh.recover()
        self.assertEqual(fresh.recover(), [])
        self.assertFalse((fresh.root / tenancy.REPORT).exists())

    def test_the_command_fails_loudly_when_something_is_missing(self):
        self.store.back_up_due()
        (self.folder / "files" / self.digest).unlink()
        for folder, whole in (("first", False), ("second", True)):
            if whole:
                (self.folder / "files" / self.digest).write_bytes(self.content)
            settings = dict(LEDGER_DATA=str(self.root / folder), LEDGER_BACKUPS=str(self.store.backup_dir), LEDGER_SITE_DATA="")
            with patch.dict("os.environ", settings), patch("sys.argv", ["online.py", "recover"]), patch("builtins.print") as shown:
                if whole:
                    online.main()
                    self.assertIn("Recovered from the newest backups", shown.call_args[0][0])
                else:
                    with self.assertRaisesRegex(SystemExit, "(?s)NOT COMPLETE.*Test.pdf, attached to invoice LAB-1"):
                        online.main()
                    shown.assert_not_called()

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
        safety = self.store.restore(self.company, self.user, name)
        self.assertEqual(live.read_bytes(), b"damaged live file")
        self.assertRegex(self.warning(), "^Test.pdf, attached to invoice LAB-1, is missing or damaged.* also delete the damaged copy")
        with closing(sqlite3.connect(books)) as db:
            self.assertEqual(db.execute("SELECT hash FROM receipts").fetchall(), [(self.digest,)])
        # Undoing it takes the file off the books again, and the warning with it.
        self.store.restore(self.company, self.user, safety)
        self.assertIsNone(self.warning())

    def test_a_restore_can_be_undone_when_a_file_was_already_lost(self):
        name = self.store.back_up(self.company)
        with closing(self.store.books(self.company, self.user, "/fixture")) as db, db:
            receipts.save(db, dict(document=1, name="Later.pdf", data=base64.b64encode(b"%PDF-later").decode()), app.field)
        later = hashlib.sha256(b"%PDF-later").hexdigest()
        (receipts.folder(self.store.books_dir / f"{self.company}.sqlite3") / later).unlink()
        safety = self.store.restore(self.company, self.user, name)
        self.assertIsNone(self.warning())
        self.store.restore(self.company, self.user, safety)
        self.assertRegex(self.warning(), "^Later.pdf, attached to invoice LAB-1, is missing")

    def test_the_owner_sees_the_warning_in_settings(self):
        (receipts.folder(self.store.books_dir / f"{self.company}.sqlite3") / self.digest).unlink()
        self.store.back_up_due()
        browser = Browser(online.Online(self.store))
        self.assertEqual(browser.post("/auth/login", email="owner@example.com", password="Fictional books only")[0], 200)
        status, data = browser.get(f"/c/{self.company}/settings/data")
        self.assertEqual((status, data["backup_warning"], data["backup_error"]), (200, self.warning(), None))
