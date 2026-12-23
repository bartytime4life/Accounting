import sqlite3
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from src import app, tax

OLD_TABLES = """
    CREATE TABLE documents(id INTEGER PRIMARY KEY REFERENCES journal(id), kind TEXT NOT NULL,
        number TEXT NOT NULL COLLATE NOCASE, party TEXT NOT NULL COLLATE NOCASE, due TEXT NOT NULL, total INTEGER NOT NULL);
    CREATE UNIQUE INDEX vendor_no ON documents(party,number) WHERE kind='bill';
    CREATE TABLE document_items(document INTEGER NOT NULL, description TEXT NOT NULL, code TEXT NOT NULL,
        quantity INTEGER NOT NULL, price INTEGER NOT NULL);
"""


class Everyday(unittest.TestCase):
    def setUp(self):
        self.db = app.connect(":memory:")
        self.addCleanup(self.db.close)
        app.initialize(self.db)
        self.invoice = dict(kind="invoice", number="1", party="Cafe", date="2026-01-05", due="2026-01-20", request_id="i",
                            tax_rate=1, items=[dict(code="4000", description="Bread", quantity="3", price="3.33", taxable=True),
                                               dict(code="4100", description="Delivery", quantity="1", price="5", taxable=False)])

    def save(self, route, *args, **values):
        app.save(self.db, route, dict(*args, **values))

    def books(self):
        books = app.snapshot(self.db)
        for entry in books["entries"]:
            self.assertEqual(sum(int(l["cents"]) for l in entry["lines"]), 0)
        return books

    def balances(self):
        return {a["code"]: int(a["balance"]) for a in self.books()["accounts"] if int(a["balance"])}

    def test_taxed_invoice(self):
        self.save("/tax-rates", name="City", percent="8.25")
        self.save("/documents", self.invoice)
        self.assertEqual(self.balances(), {"1100": 1581, "4000": -999, "4100": -500, "2200": -82})
        doc = self.books()["documents"][0]
        self.assertEqual((doc["total"], doc["tax"], doc["tax_name"], doc["tax_rate"]), ("1581", "82", "City", 82500))
        self.assertEqual([i["taxable"] for i in doc["items"]], [1, 0])
        self.save("/payments", document=1, code="1000", date="2026-01-06", amount="15.81", request_id="p")
        self.assertNotIn("1100", self.balances())

    def test_rounding(self):
        for base, rate, expected in ((999, 82500, 82), (1000, 82500, 83), (100, 45000, 5), (100, 44999, 4), (1, 1, 0)):
            self.assertEqual(tax.amount(base, rate), expected)

    def test_tax_rules(self):
        with self.assertRaises(ValueError):
            self.save("/documents", self.invoice)
        self.save("/tax-rates", name="City", percent="8.25")
        for change in (dict(tax_rate=None), dict(tax_rate="1"), dict(tax_rate=9),
                       dict(items=[dict(self.invoice["items"][1])]),
                       dict(kind="bill", items=[dict(self.invoice["items"][1], code="6000")])):
            with self.subTest(change), self.assertRaises(ValueError):
                self.save("/documents", self.invoice, **change)
        self.save("/contacts", kind="customer", name="Cafe", exempt=True)
        with self.assertRaisesRegex(ValueError, "exempt"):
            self.save("/documents", self.invoice)
        self.save("/tax-rates", id=1, active=False)
        with self.assertRaises(ValueError):
            self.save("/documents", self.invoice, party="Other")
        self.assertEqual(self.books()["entries"], [])

    def test_rate_entry(self):
        for percent in ("0", "100", "-1", "8.12345", "8,5", "", None, 8):
            with self.subTest(percent), self.assertRaises(ValueError):
                self.save("/tax-rates", name="X", percent=percent)
        self.save("/tax-rates", name="X", percent="7.4375")
        with self.assertRaises(ValueError):
            self.save("/tax-rates", name="x", percent="8")
        self.save("/tax-rates", id=1, active=False)
        self.save("/tax-rates", name="x", percent="8")
        self.assertEqual([(r["rate"], r["active"]) for r in self.books()["tax_rates"]], [(80000, 1), (74375, 0)])

    def test_void(self):
        self.save("/tax-rates", name="City", percent="8.25")
        self.save("/documents", self.invoice)
        for change in (dict(date="2026-01-04"), dict(date="9999-01-01"), dict(document=9), dict(document=None)):
            with self.subTest(change), self.assertRaises(ValueError):
                self.save("/void", dict(document=1, date="2026-02-01", request_id="v"), **change)
        self.save("/void", document=1, date="2026-02-01", request_id="v")
        self.assertEqual(self.balances(), {})
        doc = self.books()["documents"][0]
        self.assertEqual((doc["void_entry"], doc["void_day"]), (2, "2026-02-01"))
        for route, data in (("/void", dict(date="2026-02-01", request_id="w")),
                            ("/payments", dict(code="1000", date="2026-02-01", amount="1", request_id="p"))):
            with self.assertRaisesRegex(ValueError, "void"):
                self.save(route, data, document=1)

    def test_void_stops_after_payment_or_for_opening_items(self):
        self.save("/opening", date="2025-12-31", request_id="o", offset="3000", lines=[], documents=[
            dict(kind="bill", party="Mill", number="9", issued="2025-12-01", due="2026-01-01", amount="5")])
        self.save("/documents", self.invoice, tax_rate=None, items=[self.invoice["items"][1]])
        self.save("/payments", document=3, code="1000", date="2026-01-06", amount="1", request_id="p")
        for key in (2, 3):
            with self.assertRaises(ValueError):
                self.save("/void", document=key, date="2026-02-01", request_id=f"v{key}")

    def test_contacts(self):
        bill = dict(kind="bill", number="1", party="Mill", date="2026-01-05", due="2026-01-20", request_id="b",
                    items=[dict(code="6000", description="Flour", quantity="1", price="5")])
        self.save("/documents", bill)
        contact = self.books()["contacts"][0]
        self.assertEqual((contact["kind"], contact["name"]), ("vendor", "Mill"))
        self.save("/contacts", kind="vendor", id=contact["id"], name="New Mill", email="a@example.com", terms=30)
        self.assertEqual(self.books()["documents"][0]["party"], "Mill")
        with self.assertRaises(sqlite3.IntegrityError):
            self.save("/documents", bill, party="new mill", request_id="c")
        self.save("/contacts", kind="customer", name="New Mill")
        for change in (dict(name="new mill"), dict(name=""), dict(kind="x"), dict(email="bad"), dict(terms=-1), dict(terms="5"),
                       dict(phone=5), dict(id=99), dict(id="1"), dict(address="x" * 301)):
            with self.subTest(change), self.assertRaises(ValueError):
                self.save("/contacts", dict(kind="vendor", name="Another"), **change)
        self.assertEqual(len(self.books()["contacts"]), 2)

    def test_marks_contractors(self):
        self.save("/contacts", kind="vendor", name="Ann Lee", contractor=True)
        self.save("/contacts", kind="customer", name="Cafe", contractor=True)
        self.assertEqual({c["name"]: c["contractor"] for c in self.books()["contacts"]}, {"Ann Lee": 1, "Cafe": 0})
        self.save("/contacts", kind="vendor", id=self.books()["contacts"][0]["id"], name="Ann Lee", contractor=False)
        self.assertEqual(self.books()["contacts"][0]["contractor"], 0)

    def test_books_from_before_contacts_are_upgraded_once(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        with closing(app.connect(Path(temp.name) / "old.sqlite3")) as db:
            db.executescript("""CREATE TABLE journal(id INTEGER PRIMARY KEY, day TEXT NOT NULL, memo TEXT NOT NULL,
                request_id TEXT UNIQUE NOT NULL, created TEXT);""" + OLD_TABLES)
            with db:
                for i, (kind, party) in enumerate([("bill", "Mill"), ("bill", "mill"), ("invoice", "Cafe")], 1):
                    db.execute("INSERT INTO journal(id,day,memo,request_id) VALUES(?,'2026-01-01','Old',?)", (i, str(i)))
                    db.execute("INSERT INTO documents VALUES(?,?,?,?,'2026-02-01',500)", (i, kind, str(i), party))
                    db.execute("INSERT INTO document_items VALUES(?,'Old','6000',1,500)", (i,))
            for _ in range(2):
                app.initialize(db)
            books = app.snapshot(db)
        self.assertEqual([(c["kind"], c["name"]) for c in books["contacts"]], [("customer", "Cafe"), ("vendor", "Mill")])
        self.assertEqual(books["documents"][0]["contact"], books["documents"][1]["contact"])
        self.assertEqual({(d["tax"], d["void_day"], d["items"][0]["taxable"]) for d in books["documents"]}, {("0", None, 0)})
