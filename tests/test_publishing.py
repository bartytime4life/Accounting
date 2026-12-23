import hashlib
import json
import shutil
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from src import app, online, outbox, publishing, starters
from tests.test_alignment import load
from tests.test_online import OnlineTest
from tests.test_purchasing import FIXTURE, bill


def read(folder):
    """Read a folder as another app would. Returns the newest version of each bill and how many files there are."""
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    latest = {}
    for n, entry in enumerate(manifest["files"], 1):
        assert entry["name"] == f"ledger.vendor_invoice.{n:06d}.jsonl"
        content = (folder / entry["name"]).read_bytes()
        assert (len(content), hashlib.sha256(content).hexdigest()) == (entry["bytes"], entry["sha256"])
        rows = [json.loads(line) for line in content.decode().splitlines()]
        assert len(rows) == entry["records"]
        for row in rows:
            assert row["rev"] == latest.get(row["id"], dict(rev=0))["rev"] + 1
            latest[row["id"]] = row
    return latest, len(manifest["files"])


class Publishing(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name) / "outbox" / "ledger"
        self.shared = outbox.Outbox(FIXTURE, "prairie-test").read()
        self.db = self.books()
        self.box = publishing.Publisher(self.folder, "prairie-test")

    def books(self):
        db = app.connect(":memory:")
        self.addCleanup(db.close)
        app.initialize(db, *starters.build("sole", "both"))
        return db

    def send(self, path, **data):
        reply = app.act(self.db, path, data, self.shared)
        self.assertEqual(reply[1], 201, reply[0])

    def share(self, company="c"):
        self.box.share(publishing.bills(self.db, company, self.shared), "u-1")
        return self.box.errors["vendor_invoice"]

    def shared_bills(self):
        self.assertIsNone(self.share())
        return {key: row["record"] for key, row in read(self.folder)[0].items()}

    def status(self):
        return {key: record["status"] for key, record in self.shared_bills().items()}

    def test_customers_share_the_folder_with_bills(self):
        self.send("/documents", **bill((1, 5)))
        shop = {"CUS-0001": dict(status="active", name="Shop", address="", terms_days=None)}
        self.box.publish("customer", lambda last: shop, "u-1")
        self.assertIsNone(self.share())
        self.box.publish("customer", lambda last: {"CUS-0001": dict(shop["CUS-0001"], name="Shop 2")}, "u-1")
        manifest = json.loads((self.folder / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual([f["name"] for f in manifest["files"]],
                         ["ledger.customer.000001.jsonl", "ledger.vendor_invoice.000001.jsonl", "ledger.customer.000002.jsonl"])
        again = publishing.Publisher(self.folder, "prairie-test")
        again.publish("customer", lambda last: {key: record for key, (_, record) in last.items()}, "u-1")
        self.assertEqual((again.errors, len(json.loads((self.folder / "manifest.json").read_text())["files"])), ({"customer": None}, 3))

    def test_follows_the_spec(self):
        body = bill((1, 60))
        body["items"] += [dict(line=None, description="Setup", code="5000", quantity="1.25", price="10")]
        self.send("/documents", **body)
        self.send("/documents", **bill((None, 1), order=None, number="Rent", request_id="r"))
        record, = self.shared_bills().values()
        fields = load("records.json")
        self.assertLessEqual(set(fields["common"] + fields["records"]["vendor_invoice"]), set(record))
        for line in record["lines"]:
            self.assertEqual(set(fields["records"]["vendor_invoice_line"]), set(line))
        self.assertEqual((record["id"], record["vendor"], record["vendor_number"], record["total"], record["status"]),
                         ("VI-0001", "VEN-0001", "A1", 151250, "awaiting_delivery"))
        self.assertEqual([(l["purchase_order"], l["po_line"], l["qty"], l["price"]) for l in record["lines"]],
                         [("PO-1001", 1, 60, 2500), (None, None, 1, 1250)])
        self.assertEqual(publishing.SPEC, load("records.json")["version"])
        self.assertLessEqual({"void", "paid", "partially_paid", "on_hold", "awaiting_delivery", "approved"}, set(load("statuses.json")["records"]["vendor_invoice"]))

    def test_status_follows_deliveries_and_payments(self):
        self.send("/documents", **bill((1, 60)))
        self.assertEqual(self.status(), {"VI-0001": "awaiting_delivery"})
        order = self.shared["records"]["purchase_order"].pop("PO-1001")
        self.assertEqual(self.status(), {"VI-0001": "on_hold"})
        self.shared["records"]["purchase_order"]["PO-1001"] = order
        order["lines"][0]["received_qty"] = 60
        self.assertEqual(self.status(), {"VI-0001": "approved"})
        for amount, status in (("100", "partially_paid"), ("1400", "paid")):
            self.send("/payments", document=1, amount=amount, code="1000", date="2026-01-07", request_id=amount)
            self.assertEqual(self.status(), {"VI-0001": status})
        self.send("/documents", **bill((1, 5), number="A2", request_id="b2"))
        self.send("/void", document=4, date="2026-01-07", request_id="v")
        self.assertEqual(self.status(), {"VI-0001": "paid", "VI-0002": "void"})
        self.assertEqual(self.shared_bills()["VI-0001"]["paid"], 150000)

    def test_writes_only_what_changed(self):
        self.assertIsNone(self.share())
        self.assertEqual(read(self.folder), ({}, 0))
        self.send("/documents", **bill((1, 5)))
        self.share()
        before = {p.name: p.read_bytes() for p in self.folder.iterdir()}
        self.share()
        self.box = publishing.Publisher(self.folder, "prairie-test")
        self.share()
        self.assertEqual({p.name: p.read_bytes() for p in self.folder.iterdir()}, before)

    def test_restored_books_never_reuse_a_number(self):
        self.send("/documents", **bill((1, 5)))
        self.share()
        self.db = self.books()
        self.send("/documents", **bill((1, 6), number="B", request_id="other"))
        self.assertEqual({k: (r["status"], r["vendor_number"]) for k, r in self.shared_bills().items()},
                         {"VI-0001": ("void", "A1"), "VI-0002": ("approved", "B")})
        # The same journal number in another company is another bill.
        self.assertIsNone(self.share("d"))
        self.assertEqual(sorted(read(self.folder)[0]), ["VI-0001", "VI-0002", "VI-0003"])

    def test_continues_after_stopping_between_the_two_steps(self):
        self.send("/documents", **bill((1, 5)))
        self.folder.mkdir(parents=True)
        (self.folder / "ledger.vendor_invoice.000001.jsonl").write_text("half")
        self.assertEqual(list(self.shared_bills()), ["VI-0001"])

    def test_stops_when_its_files_were_changed(self):
        for n in (1, 2):
            self.send("/documents", **bill((1, n), number=f"A{n}", request_id=f"b{n}"))
            self.share()
        first = self.folder / "ledger.vendor_invoice.000001.jsonl"
        content = first.read_bytes()
        self.send("/void", document=1, date="2026-01-07", request_id="v")
        count = len(list(self.folder.iterdir()))
        first.write_bytes(content + b" ")
        self.assertIn("was changed after it was shared", self.share())
        first.unlink()
        self.assertIn("is missing", self.share())
        self.assertEqual(len(list(self.folder.iterdir())), count - 1)
        first.write_bytes(content)
        self.assertEqual(self.status()["VI-0001"], "void")
        (self.folder / "manifest.json").rename(self.folder / "aside")
        self.assertIn("manifest.json is missing", self.share())
        shutil.rmtree(self.folder)
        self.assertEqual(self.status(), {"VI-0001": "void", "VI-0002": "approved"})
        self.box.site = "elsewhere"
        self.assertIn("another site", self.share())


class Online(OnlineTest):
    def test_shares_after_each_action_and_reports_problems(self):
        folder = self.root / "outbox" / "ledger"
        shutil.copytree(FIXTURE, folder.parent / "purchasing")
        self.site = self.owner.site = online.Online(self.store, shared=outbox.Outbox(folder.parent / "purchasing", "prairie-test"))
        self.site.share_bills()
        self.assertFalse(folder.exists())
        self.owner.post(self.base + "/purchasing/connect", on=True)
        self.assertEqual(read(folder), ({}, 0))
        self.owner.post(self.base + "/documents", **bill((1, 5)))
        row = read(folder)[0]["VI-0001"]
        self.assertEqual((row["by"], row["record"]["status"]), ("u-1", "approved"))
        name = self.owner.post(self.base + "/backups/create") and self.owner.get(self.base + "/settings/data")[1]["backups"][0]["name"]
        self.owner.post(self.base + "/void", document=1, date="2026-01-07", request_id="v")
        self.assertEqual(read(folder)[0]["VI-0001"]["record"]["status"], "void")
        self.assertEqual(self.owner.post(self.base + "/backups/restore", name=name)[0], 200)
        self.assertEqual(read(folder)[0]["VI-0001"]["record"]["status"], "approved")
        path = folder / "ledger.vendor_invoice.000001.jsonl"
        path.write_bytes(path.read_bytes() + b" ")
        self.assertEqual(self.owner.post(self.base + "/void", document=1, date="2026-01-07", request_id="v2")[0], 201)
        self.assertIn("was changed", self.owner.get(self.base + "/settings/data")[1]["purchasing"]["error"])


if __name__ == "__main__":
    unittest.main()
