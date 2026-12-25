import hashlib
import json
import shutil
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from src import app, online, outbox, publishing, starters
from tests.test_alignment import load
from tests.test_online import OnlineTest
from tests.test_purchasing import FIXTURE, bill

YEAR = dict(code="5000", start="2026-01-01", end="2026-12-31", amount="12000")


def read(folder, kind="vendor_invoice"):
    """Read a folder as another app would. Returns the newest version of each record of one kind and how many files hold them."""
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    latest = {}
    files = [f for f in manifest["files"] if f["name"].split(".")[1] == kind]
    for n, entry in enumerate(files, 1):
        assert entry["name"] == f"ledger.{kind}.{n:06d}.jsonl"
        content = (folder / entry["name"]).read_bytes()
        assert (len(content), hashlib.sha256(content).hexdigest()) == (entry["bytes"], entry["sha256"])
        rows = [json.loads(line) for line in content.decode().splitlines()]
        assert len(rows) == entry["records"]
        for row in rows:
            assert row["rev"] == latest.get(row["id"], dict(rev=0))["rev"] + 1
            latest[row["id"]] = row
    return latest, len(files)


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
        self.box.share(publishing.bills(self.db, company, self.shared), publishing.payments(self.db, company), "u-1")
        return self.box.errors["vendor_invoice"] or self.box.errors["payment"]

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

    def paid(self):
        self.assertIsNone(self.share())
        return {key: row["record"] for key, row in read(self.folder, "payment")[0].items()}

    def test_payments_name_their_bill(self):
        self.send("/documents", **bill((1, 5)))
        self.send("/documents", **bill((1, 5), number="A2", request_id="b2"))
        self.send("/documents", **bill((None, 1), order=None, number="Rent", request_id="r"))
        self.assertEqual(self.paid(), {})
        self.send("/payments", applies=[dict(document=1, amount="100"), dict(document=2, amount="125"), dict(document=3, amount="10")],
                  code="1000", date="2026-01-07", request_id="p")
        found = self.paid()
        self.assertEqual({key: (p["status"], p["vendor_invoice"], p["amount"], p["account"], p["payment_date"]) for key, p in found.items()},
                         {"PAY-0001": ("recorded", "VI-0001", 10000, "1000", "2026-01-07"), "PAY-0002": ("recorded", "VI-0002", 12500, "1000", "2026-01-07")})
        fields = load("records.json")
        for record in found.values():
            self.assertLessEqual(set(fields["common"] + fields["records"]["payment"]), set(record))
            self.assertIsNone(record["approved_by"])
        self.assertLessEqual({"recorded", "reconciled", "void"}, set(load("statuses.json")["records"]["payment"]))

    def test_payments_follow_the_bank_and_corrections(self):
        self.send("/documents", **bill((1, 5)))
        self.send("/payments", document=1, amount="100", code="1000", date="2026-01-07", request_id="p")
        self.assertEqual(self.paid()["PAY-0001"]["status"], "recorded")
        self.db.execute("INSERT INTO statements(code,start,end,opening,ending) VALUES('1000','2026-01-01','2026-01-31',0,-10000)")
        self.db.execute("INSERT INTO bank_rows(statement,day,memo,cents,ref,entry) VALUES(1,'2026-01-08','Check',-10000,'',2)")
        self.assertEqual(self.paid()["PAY-0001"]["status"], "recorded")  # The statement is still a draft.
        self.db.execute("UPDATE statements SET finished='2026-02-01'")
        self.assertEqual(self.paid()["PAY-0001"]["status"], "reconciled")
        self.db.execute("DELETE FROM statements")
        self.db.commit()
        self.send("/reverse", entry=2, date="2026-01-09", request_id="u")
        self.send("/payments", document=1, amount="125", code="1000", date="2026-01-09", request_id="again")
        self.assertEqual({key: (p["status"], p["amount"]) for key, p in self.paid().items()}, {"PAY-0001": ("void", 10000), "PAY-0002": ("recorded", 12500)})
        self.db = self.books()  # Restored from before any of it.
        self.assertEqual({p["status"] for p in self.paid().values()}, {"void"})

    def test_first_bill_and_payment_survive_an_interrupted_manifest_update(self):
        self.send("/documents", **bill((1, 5)))
        self.send("/payments", document=1, amount="125", code="1000", date="2026-01-07", request_id="p")
        place = self.box.place

        def stop_before_commit(name, content):
            if name == "manifest.json" and (self.folder / "ledger.payment.000001.jsonl").exists():
                raise OSError("Interrupted before publishing the pair")
            place(name, content)

        with patch.object(self.box, "place", stop_before_commit):
            self.assertIsNotNone(self.share())
        self.assertEqual(read(self.folder), ({}, 0))
        self.assertEqual(read(self.folder, "payment"), ({}, 0))
        self.box = publishing.Publisher(self.folder, "prairie-test")
        self.assertEqual(self.status(), {"VI-0001": "paid"})
        self.assertEqual(self.paid()["PAY-0001"]["vendor_invoice"], "VI-0001")
        self.assertEqual([read(self.folder, kind)[1] for kind in ("vendor_invoice", "payment")], [1, 1])

    def test_payment_and_undo_never_publish_half_an_update(self):
        self.send("/documents", **bill((1, 5)))
        self.assertEqual(self.status(), {"VI-0001": "approved"})
        manifest = self.folder / "manifest.json"
        place = self.box.place

        def payment_error(name, content):
            if name.startswith("ledger.payment."):
                raise OSError("Cannot write the payment batch")
            place(name, content)

        for step, (status, paid, payment) in enumerate((("paid", 12500, "recorded"), ("approved", 0, "void")), 1):
            if step == 1:
                self.send("/payments", document=1, amount="125", code="1000", date="2026-01-07", request_id="p")
            else:
                self.send("/reverse", entry=2, date="2026-01-09", request_id="u")
            before = manifest.read_bytes()
            with patch.object(self.box, "place", payment_error):
                self.assertIsNotNone(self.share())
            self.assertEqual(manifest.read_bytes(), before)
            self.assertIsNone(self.share())
            invoice = read(self.folder)[0]["VI-0001"]
            transfer = read(self.folder, "payment")[0]["PAY-0001"]
            self.assertEqual((invoice["rev"], invoice["record"]["status"], invoice["record"]["paid"]), (step + 1, status, paid))
            self.assertEqual((transfer["rev"], transfer["record"]["status"]), (step, payment))

    def budgets(self, company="c"):
        self.box.share_budgets(publishing.budgets(self.db, company), "u-1")
        self.assertIsNone(self.box.errors["budget"])
        return {key: row["record"] for key, row in read(self.folder, "budget")[0].items()}

    def test_only_chosen_budgets_are_shared(self):
        self.send("/budgets", **YEAR)
        self.assertEqual(self.budgets(), {})
        self.send("/budgets", **YEAR, id=1, shared=True)
        record = self.budgets()["BUD-0001"]
        rules = load("records.json")
        self.assertLessEqual(set(rules["common"] + rules["records"]["budget"]), set(record))
        self.assertEqual([record[k] for k in ("status", "account", "period_start", "period_end", "amount", "currency")],
                         ["active", "5000", "2026-01-01", "2026-12-31", 1200000, "USD"])
        self.budgets()
        self.assertEqual(read(self.folder, "budget")[1], 1)  # Nothing changed, so nothing new is written.

    def test_a_budget_keeps_its_number(self):
        self.send("/budgets", **YEAR, shared=True)
        self.budgets()
        self.send("/budgets", **dict(YEAR, amount="5"), id=1, shared=True)
        self.assertEqual(self.budgets()["BUD-0001"]["amount"], 500)
        self.send("/budgets", **YEAR, id=1)
        self.assertEqual(self.budgets()["BUD-0001"]["status"], "inactive")
        self.send("/budgets", **YEAR, id=1, shared=True)
        self.assertEqual(self.budgets()["BUD-0001"]["status"], "active")
        self.send("/budgets", id=1, remove=True)
        self.send("/budgets", **YEAR, shared=True)  # The same dates again are still another budget.
        self.assertEqual({key: r["status"] for key, r in self.budgets().items()}, {"BUD-0001": "inactive", "BUD-0002": "active"})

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


    def books_file(self):
        return json.loads((self.folder / "books.json").read_text(encoding="utf-8"))

    def test_the_summary_compares_every_unpaid_bill_with_accounts_payable(self):
        self.send("/documents", **bill((1, 5)))
        self.send("/documents", **bill((None, 1), order=None, number="Rent", request_id="r"))
        self.send("/payments", document=1, amount="100", code="1000", date="2026-01-07", request_id="p")
        self.assertEqual(publishing.totals(self.db), dict(payables=dict(difference=0), inventory=None))
        with self.db:
            app.post(self.db, "2026-01-08", "Typed by hand", "hand", {"2000": -2500, "5000": 2500})
        self.assertEqual(publishing.totals(self.db)["payables"], dict(difference=2500))
        self.send("/void", document=2, date="2026-01-08", request_id="v")
        self.assertEqual(publishing.totals(self.db)["payables"], dict(difference=2500))

    def test_the_summary_has_the_inventory_account_only_when_it_is_used(self):
        self.assertIsNone(publishing.totals(self.db)["inventory"])
        with self.db:
            app.post(self.db, "2026-01-08", "Stock", "a", {"1200": 11100, "5000": -11100})
            app.post(self.db, "2026-02-08", "Later", "b", {"1200": 900, "5000": -900})
        day = publishing.date(2026, 1, 31)
        self.assertEqual(publishing.totals(self.db, day)["inventory"], dict(account="1200", balance=11100))
        with self.db:
            self.db.execute("INSERT INTO accounts(code,name,kind) VALUES('1210','Finished inventory','Asset')")
        self.assertIsNone(publishing.totals(self.db, day)["inventory"])

    def test_the_summary_is_replaced_and_never_listed(self):
        self.box.share_books(dict(payables=None))
        self.assertFalse(self.folder.exists())
        self.assertIsNone(self.share())
        files = (self.folder / "manifest.json").read_bytes()
        self.box.share_books(dict(payables=dict(difference=0), inventory=None))
        self.box.share_books(dict(shipments=dict(settled={"SH-0001": False})))
        today = str(publishing.date.today())
        self.assertEqual(self.books_file(), dict(spec="0.2.3", site="prairie-test", module="ledger", currency="USD",
                         payables=dict(difference=0, as_of=today), shipments=dict(settled={"SH-0001": False}, as_of=today)))
        with patch.object(self.box, "place") as place:
            self.box.share_books(dict(payables=dict(difference=0)))
            place.assert_not_called()
        self.box.share_books(dict(shipments=None))
        self.assertNotIn("shipments", self.books_file())
        self.assertEqual((self.folder / "manifest.json").read_bytes(), files)
        self.assertIsNone(self.share())  # The file beside them doesn't disturb the records.
        (self.folder / "books.json").write_text('{"half')
        self.box.share_books(dict(payables=dict(difference=1)))
        self.assertEqual((self.books_file()["payables"]["difference"], self.box.errors["books"]), (1, None))
        publishing.Publisher(self.folder, "other").share_books(dict(payables=None))
        self.assertIn("payables", self.books_file())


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
        self.assertEqual(json.loads((folder / "books.json").read_text())["payables"]["difference"], 0)
        self.owner.post(self.base + "/payments", document=1, amount="50", code="1000", date="2026-01-07", request_id="p")
        self.assertEqual(read(folder, "payment")[0]["PAY-0001"]["record"]["vendor_invoice"], "VI-0001")
        self.assertEqual(self.owner.post(self.base + "/reverse", entry=2, date="2026-01-07", request_id="u")[0], 201)
        path = folder / "ledger.vendor_invoice.000001.jsonl"
        path.write_bytes(path.read_bytes() + b" ")
        self.assertEqual(self.owner.post(self.base + "/void", document=1, date="2026-01-07", request_id="v2")[0], 201)
        self.assertIn("was changed", self.owner.get(self.base + "/settings/data")[1]["purchasing"]["error"])
        self.owner.post(self.base + "/purchasing/connect", on=False)
        self.assertNotIn("payables", json.loads((folder / "books.json").read_text()))

    def test_shares_budgets_and_accountants_only_read_them(self):
        folder = self.root / "outbox" / "ledger"
        shutil.copytree(FIXTURE, folder.parent / "purchasing")
        self.site = self.owner.site = online.Online(self.store, shared=outbox.Outbox(folder.parent / "purchasing", "prairie-test"))
        self.owner.post(self.base + "/purchasing/connect", on=True)
        self.assertEqual(self.owner.post(self.base + "/budgets", **YEAR, shared=True)[0], 201)
        self.assertEqual([(r["by"], r["record"]["amount"]) for r in read(folder, "budget")[0].values()], [("u-1", 1200000)])
        self.assertEqual(self.owner.post(self.base + "/budgets", id=1, remove=True)[0], 201)
        self.assertEqual(read(folder, "budget")[0]["BUD-0001"]["record"]["status"], "inactive")
        reader = self.member("reader@example.com", "accountant")
        self.assertEqual(reader.post(self.base + "/budgets", **YEAR)[0], 403)


if __name__ == "__main__":
    unittest.main()
