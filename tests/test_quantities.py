import csv
import io
import zipfile

from src import app, exporting, quantities
from tests.test_sorting import Books


class Quantities(Books):
    def bill(self, *items, kind="invoice", path="/documents", status=201, **more):
        code = "4100" if kind == "invoice" else "6100"
        return self.send(path, dict(dict(kind=kind, number=more.pop("number", "1"), party="Birch", date="2026-01-02", due="2026-02-01",
                                         items=[dict(description="Work", code=code, quantity=q, price=p) for q, p in items]), **more), status)

    def test_reads_and_shows(self):
        for text, stored, shown in (("3", (3, 1), "3"), ("1.50", (15, 10), "1.5"), ("0.25", (25, 100), "0.25"), ("12.05", (1205, 100), "12.05"), ("2.00", (2, 1), "2")):
            self.assertEqual(quantities.read(text), stored)
            self.assertEqual(quantities.show(dict(quantity=stored[0], per=stored[1])), shown)
        self.assertEqual(quantities.show(dict(quantity=123450, per=100), ","), "1,234.50")
        for text in ("0", "0.00", "1.234", "-1", ".5", "1e3", "1234567", "one", ""):
            with self.assertRaises(ValueError):
                quantities.read(text)

    def test_hours_on_an_invoice(self):
        self.bill(("1.5", "85.50"), ("0.25", "3.33"), ("2", "10"))
        books = app.snapshot(self.db)
        doc = books["documents"][0]
        self.assertEqual([(i["quantity"], i["per"]) for i in doc["items"]], [(15, 10), (25, 100), (2, 1)])
        self.assertEqual(doc["total"], str(12825 + 83 + 2000))
        self.send("/credits", dict(document=doc["id"], date="2026-01-03", items=[dict(item=0, amount="128.25"), dict(item=1, amount="0.83")]))
        self.send("/credits", dict(document=doc["id"], date="2026-01-03", items=[dict(item=1, amount="0.01")]), 400)
        with exporting.books(self.db) as found:
            rows = list(csv.DictReader(io.StringIO(zipfile.ZipFile(found).read("items.csv").decode("utf-8-sig"))))
        self.assertEqual([(r["Quantity"], r["Amount"]) for r in rows], [("1.5", "128.25"), ("0.25", "0.83"), ("2", "20.00")])

    def test_estimates_and_repeats_keep_them(self):
        self.bill(("1.25", "100"), path="/estimates")
        self.assertEqual(app.snapshot(self.db)["estimates"][0]["items"][0]["per"], 100)
        self.bill(("1.25", "100"))
        self.send("/repeats", dict(action="start", document=1, every="month", terms=30, next="2026-02-02"))
        self.assertEqual(app.snapshot(self.db)["repeats"][0]["total"], "12500")
        self.send("/repeats", dict(action="post", invoices=[dict(id=1, next="2026-02-02", date="2026-02-02", number="2")]))
        self.assertEqual([d["total"] for d in app.snapshot(self.db)["documents"]], ["12500", "12500"])

    def test_refuses_an_amount_that_rounds_to_nothing(self):
        self.assertIn("unit price", self.bill(("0.01", "0.01"), status=400))
        self.assertIn("quantity", self.bill(("1.234", "5"), status=400))

    def test_older_books_are_upgraded_once(self):
        self.bill(("2", "10"))
        for table in ("document_items", "estimate_items", "repeat_items"):
            self.db.execute(f"ALTER TABLE {table} DROP COLUMN per")
        for _ in range(2):
            app.initialize(self.db)
        self.assertEqual(app.snapshot(self.db)["documents"][0]["items"][0]["per"], 1)
