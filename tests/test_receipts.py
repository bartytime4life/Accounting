import base64
import io
import shutil
import sqlite3
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock
from zipfile import ZipFile

from src import app, receipts, starters, tenancy
from tests.test_crediting import document
from tests.test_online import OnlineTest

PDF, PNG = b"%PDF-1.4 receipt", b"\x89PNG\r\n\x1a\nphoto"


def file(content=PDF, name="Paper.pdf", **change):
    return dict(dict(document=1, name=name, data=base64.b64encode(content).decode()), **change)


class Receipts(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "ledger.sqlite3"
        self.db = app.connect(self.path)
        self.addCleanup(self.db.close)
        app.initialize(self.db, *starters.build("sole", "both"))
        self.send("/documents", document())

    def send(self, path, body, status=201):
        reply = app.act(self.db, path, body)
        self.assertEqual(reply[1], status, reply[0])
        return reply[0]

    def refused(self, body, message):
        before = list(self.db.iterdump())
        self.assertIn(message, self.send("/receipts", body, 400))
        self.assertEqual(list(self.db.iterdump()), before)

    def test_attach_view_and_remove(self):
        self.send("/receipts", file())
        self.send("/receipts", file(PNG, 'a/b"é\r\n.png'))
        self.assertEqual([(r["id"], r["document"], r["name"], r["size"]) for r in app.snapshot(self.db)["receipts"]],
                         [(1, 1, "Paper.pdf", len(PDF)), (2, 1, "a-b-é--.png", len(PNG))])
        self.assertEqual(receipts.read(self.db, "1"), (PDF, "application/pdf", "inline; filename*=UTF-8''Paper.pdf"))
        self.assertEqual(receipts.read(self.db, "2")[1:], ("image/png", "inline; filename*=UTF-8''a-b-%C3%A9--.png"))
        self.send("/receipts", dict(remove=1))
        self.assertIsNone(receipts.read(self.db, "1"))
        self.assertEqual(len(list(self.path.with_suffix(".files").iterdir())), 2)
        self.refused(dict(remove=1), "already removed")
        self.send("/receipts", file())

    def test_refuses_what_it_cannot_keep(self):
        self.send("/receipts", file())
        self.refused(file(name="copy.pdf"), "already attached")
        self.refused(file(b"<script>alert(1)</script>"), "PDF, JPEG or PNG")
        self.refused(file(b""), "PDF, JPEG or PNG")
        self.refused(file(PDF.ljust(receipts.MOST + 1)), "up to 3 MB")
        self.refused(file(data="not base64!"), "could not be read")
        self.refused(file(data=None), "could not be read")
        for key in (2, 0, "1", True, 2**70, None):
            self.refused(file(PNG, document=key), "Unknown invoice or bill")
        for key in ("", "0", "x", "1/../2", "-1", "9" * 30, "2"):
            self.assertIsNone(receipts.read(self.db, key), key)
        with mock.patch.object(receipts, "EACH", 1):
            self.refused(file(PNG), "up to 1 files")
        with mock.patch.object(receipts, "TOTAL", len(PDF)):
            self.refused(file(PNG), "2 GB limit")

    def test_largest_file_fits_in_a_request(self):
        body = file(PDF.ljust(receipts.MOST), "é" * 120)
        self.assertLess(len(str(body)) + 1000, app.body_limit("/receipts"))
        self.assertLess(app.body_limit("/receipts"), 5 * 1024 * 1024)
        self.send("/receipts", body)

    def test_export_has_the_files(self):
        self.send("/receipts", file())
        self.send("/receipts", file(PNG, "b.png"))
        (self.path.with_suffix(".files") / self.db.execute("SELECT hash FROM receipts WHERE id=2").fetchone()[0]).unlink()
        with self.send("/export", {}, 200) as out, ZipFile(io.BytesIO(out.read())) as archive:
            self.assertEqual(archive.read("receipts/1-Paper.pdf"), PDF)
            self.assertIn("receipts/1-Paper.pdf", archive.read("receipts.csv").decode())
            self.assertIn("could not be found: 1", archive.read("README.txt").decode())

    def test_opening_bill_keeps_its_file(self):
        with closing(app.connect(self.path.with_name("other.sqlite3"))) as db:
            app.initialize(db, *starters.build("sole", "both"))
            reply = app.act(db, "/opening", dict(date="2026-01-01", request_id="o", offset="3000", lines=[], documents=[
                dict(kind="bill", number="9", party="Oak", issued="2025-12-01", due="2026-01-09", amount="5")]))
            self.assertEqual(reply[1], 201, reply[0])
            self.assertEqual(app.act(db, "/receipts", file(document=db.execute("SELECT id FROM documents").fetchone()[0]))[1], 201)
            self.assertIn("Remove it first", app.act(db, "/opening", dict(undo=True))[0])
            app.act(db, "/receipts", dict(remove=1))
            self.assertEqual(app.act(db, "/opening", dict(undo=True))[1], 201)


class Online(OnlineTest):
    def setUp(self):
        super().setUp()
        self.assertEqual(self.owner.post(self.base + "/documents", **document())[0], 201)
        self.assertEqual(self.owner.post(self.base + "/receipts", **file())[0], 201)
        self.live = self.root / "books" / f"{self.company}.files"

    def view(self, browser, key=1):
        return browser.get(f"{self.base}/receipts/{key}")

    def test_who_can_see_and_change_files(self):
        reader = self.member("cpa@example.com", "accountant")
        self.assertEqual(self.view(reader), (200, PDF))
        self.assertEqual((reader.headers["Content-Type"], reader.headers["X-Content-Type-Options"]), ("application/pdf", "nosniff"))
        self.assertIn("Paper.pdf", reader.headers["Content-Disposition"])
        for body in (file(PNG), dict(remove=1)):
            self.assertEqual(reader.post(self.base + "/receipts", **body)[0], 403)
        self.assertEqual(self.view(self.join("x@example.com"))[0], 404)
        self.assertEqual(self.view(self.owner, 2)[0], 404)
        self.owner.post(self.base + "/receipts", remove=1)
        actions = [h["action"] for h in self.history()]
        self.assertEqual((actions[0], actions.count("/receipts")), ("/receipts/remove", 1))

    def test_restoring_a_backup_brings_the_file_back(self):
        self.owner.post(self.base + "/backups/create")
        self.owner.post(self.base + "/receipts", remove=1)
        shutil.rmtree(self.live)
        name = self.owner.get(self.base + "/settings/data")[1]["backups"][0]["name"]
        self.assertEqual(self.owner.post(self.base + "/backups/restore", name=name)[0], 200)
        self.assertEqual(self.view(self.owner), (200, PDF))

    def test_backups_share_one_copy_and_rebuild_a_lost_server(self):
        for _ in range(3):
            self.owner.post(self.base + "/backups/create")
        self.store.back_up_due(age=0)
        self.assertEqual(len(list((self.root / "backups" / self.company / "files").iterdir())), 1)
        self.assertEqual(len(self.store.backups(self.company)), 4)
        with TemporaryDirectory() as fresh:
            store = tenancy.Store(fresh, self.root / "backups")
            self.assertEqual(store.recover(), [])
            path = Path(fresh) / "books" / f"{self.company}.sqlite3"
            with closing(sqlite3.connect(path)) as db:
                db.row_factory = sqlite3.Row
                self.assertEqual(receipts.read(db, "1")[0], PDF)


if __name__ == "__main__":
    unittest.main()
