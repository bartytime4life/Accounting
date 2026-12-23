import csv
import io
import unittest
from zipfile import ZipFile

from src import app, exporting, starters
from tests.test_crediting import document
from tests.test_online import OnlineTest


def files(content):
    with ZipFile(io.BytesIO(content)) as archive:
        return {name: archive.read(name).decode("utf-8-sig") for name in archive.namelist()}


def table(text):
    return list(csv.DictReader(io.StringIO(text, newline="")))


class Export(unittest.TestCase):
    def setUp(self):
        self.db = app.connect(":memory:")
        self.addCleanup(self.db.close)
        app.initialize(self.db, *starters.build("sole", "both"))

    def send(self, path, body, status=201):
        reply = app.act(self.db, path, body)
        self.assertEqual(reply[1], status, reply[0])
        if path != "/export":
            return reply[0]
        with reply[0] as file:
            return file.read()

    def test_everything_is_there_and_adds_up(self):
        self.send("/tax-rates", dict(name="City", percent="8.25"))
        self.send("/documents", document(tax_rate=1, party='=HYPERLINK("x")'))
        self.send("/payments", dict(document=1, code="1000", date="2026-01-10", amount="100", reference="-5", request_id="p"))
        self.send("/credits", dict(document=1, date="2026-01-20", code="1000", request_id="c", reason="Dégât\nline two", items=[dict(item=0, amount="50")]))
        self.send("/documents", document(kind="bill", number="B", request_id="b", items=[dict(description="Paper", code="6100", quantity="1", price="40")]))
        self.send("/void", dict(document=5, date="2026-01-21", request_id="v"))
        before = list(self.db.iterdump())
        out = files(self.send("/export", {}, 200))
        self.assertEqual(list(self.db.iterdump()), before)
        journal = table(out["journal.csv"])
        self.assertEqual(len(journal), self.db.execute("SELECT count(*) FROM lines").fetchone()[0])
        cents = [sum(round(float(r[side]) * 100) for r in journal) for side in ("Debit", "Credit")]
        self.assertEqual(cents[0], cents[1])
        self.assertIn(f"add up to {exporting.dollars(cents[0])}", out["README.txt"])
        books = app.snapshot(self.db)
        self.assertEqual({r["Code"]: r["Balance"] for r in table(out["accounts.csv"])},
                         {a["code"]: exporting.dollars(int(a["balance"])) for a in books["accounts"]})
        invoice, bill = table(out["invoices.csv"])[0], table(out["bills.csv"])[0]
        self.assertEqual([invoice[k] for k in ("Before tax", "Sales tax", "Total", "Paid less refunds", "Credited", "Balance")],
                         ["119.99", "8.25", "128.24", "74.11", "54.13", "0.00"])
        self.assertEqual(invoice["Customer"], '\'=HYPERLINK("x")')
        self.assertEqual((bill["Balance"], bill["Voided"]), ("0.00", "2026-01-21"))
        self.assertEqual(table(out["payments.csv"])[0]["Reference"], "'-5")
        self.assertEqual(table(out["credits.csv"])[0]["Reason"], "Dégât\nline two")

    def test_no_table_is_forgotten(self):
        self.db.execute("CREATE TABLE later(id INTEGER, note TEXT)")
        self.db.execute("INSERT INTO later VALUES(7,'kept')")
        self.db.commit()
        self.assertEqual(table(files(self.send("/export", {}, 200))["other/later.csv"]), [dict(id="7", note="kept")])
        tables = {r[0] for r in self.db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        self.assertLessEqual(exporting.SHOWN, tables)
        for name in exporting.SHOWN:
            self.assertTrue(any(name in query for _, _, query in exporting.SHEETS), name)

    def test_negative_amounts(self):
        self.assertEqual([exporting.dollars(n) for n in (0, 5, -5, -12345)], ["0.00", "0.05", "-0.05", "-123.45"])


class Access(OnlineTest):
    def test_members_can_export_and_it_is_recorded(self):
        self.entry(self.owner, "one")
        reader = self.member("cpa@example.com", "accountant")
        status, content = reader.post(self.base + "/export")
        self.assertEqual((status, reader.headers["Content-Type"]), (200, "application/zip"))
        out = files(content)
        self.assertEqual(len(table(out["journal.csv"])), 2)
        self.assertNotIn("owner@example.com", "".join(out.values()))
        self.assertEqual(self.history()[0]["action"], "/export")
        self.assertEqual(self.join("x@example.com").post(self.base + "/export")[0], 404)


if __name__ == "__main__":
    unittest.main()
