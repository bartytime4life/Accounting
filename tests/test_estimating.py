import unittest

from src import app, starters
from tests import test_invoice_pdf
from tests.test_crediting import document
from tests.test_exporting import files, table
from tests.test_online import OnlineTest


def estimate(**change):
    body = document(**dict(dict(number="E-1", tax_rate=1), **change))
    return {k: v for k, v in body.items() if k not in ("kind", "request_id")}


class Estimates(unittest.TestCase):
    drawn = test_invoice_pdf.InvoicePdf.drawn

    def setUp(self):
        self.seq = 0
        self.db = app.connect(":memory:")
        self.addCleanup(self.db.close)
        app.initialize(self.db, *starters.build("sole", "both"))
        self.send("/tax-rates", dict(name="Austin", percent="8.25"))

    def send(self, path, body, status=201):
        self.seq += 1
        reply = app.act(self.db, path, dict(body, request_id=f"r{self.seq}"))
        self.assertEqual(reply[1], status, reply[0])
        return reply[0]

    def refused(self, path, body, message):
        before = list(self.db.iterdump())
        self.assertIn(message, self.send(path, body, 400))
        self.assertEqual(list(self.db.iterdump()), before)

    def only(self):
        [row] = app.snapshot(self.db)["estimates"]
        return row

    def test_an_estimate_leaves_the_books_alone(self):
        self.send("/estimates", estimate())
        books = app.snapshot(self.db)
        self.assertEqual((books["entries"], books["documents"]), ([], []))
        self.assertEqual((self.only()["total"], self.only()["tax"], self.only()["tax_name"]), ("12824", "825", "Austin"))
        self.assertEqual([(i["description"], i["price"], i["taxable"]) for i in self.only()["items"]], [("Repair", "3333", 1), ("Parts", "2000", 0)])

    def test_edit_replaces_everything_and_reopens(self):
        self.send("/estimates", estimate())
        self.send("/estimates", dict(id=1, declined=True))
        self.assertEqual(self.only()["declined"], 1)
        self.send("/estimates", dict(estimate(party="Cedar", due=""), id=1, items=[dict(description="All", code="4100", quantity="1", price="5", taxable=True)]))
        row = self.only()
        self.assertEqual((row["party"], row["expires"], row["total"], row["declined"], len(row["items"])), ("Cedar", None, "541", 0, 1))

    def test_becomes_one_invoice_until_that_is_voided(self):
        self.send("/estimates", estimate())
        self.send("/documents", dict(document(number="1", tax_rate=1), estimate=1))
        self.assertEqual(self.only()["document"], 1)
        self.refused("/documents", dict(document(number="2"), estimate=1), "already became an invoice")
        self.refused("/estimates", dict(estimate(), id=1), "already became an invoice")
        self.refused("/estimates", dict(id=1, declined=True), "already became an invoice")
        self.send("/void", dict(document=1, date="2026-01-06"))
        self.assertIsNone(self.only()["document"])
        self.send("/documents", dict(document(number="2"), estimate=1))
        self.assertEqual(self.only()["document"], 3)

    def test_refuses_what_makes_no_sense(self):
        self.send("/estimates", estimate())
        self.refused("/estimates", estimate(number="e-1"), "already used")
        self.refused("/estimates", estimate(number="2", due="2026-01-01"), "can't expire before")
        self.refused("/estimates", estimate(number="2", items=[]), "Include 1–80 items")
        self.refused("/estimates", estimate(number="2", tax_rate=9), "current sales tax rate")
        for key in (2, "1", True, -1, 2**70):
            self.refused("/estimates", dict(estimate(number="2"), id=key), "Unknown estimate")
        for key in (2, "1", True, 2**70):
            self.refused("/documents", dict(document(), estimate=key), "missing or already")
        bill = dict(document(kind="bill", items=[dict(description="Paper", code="6100", quantity="1", price="4")]), estimate=1)
        self.refused("/documents", bill, "missing or already")

    def test_pdf_and_export(self):
        self.send("/letterhead", dict(name="Acme", address="", email="", phone="", payment="Pay by check"))
        self.send("/estimates", estimate())
        text = " ".join(self.drawn(1, "/estimate-pdf", estimate=1)[0])
        for part in ("ESTIMATE", "Valid until", "Estimated total (USD)", "$128.24", "Austin"):
            self.assertIn(part, text)
        for part in ("INVOICE", "Balance due", "Pay by check"):
            self.assertNotIn(part, text)
        self.assertIn("Unknown estimate", self.send("/estimate-pdf", dict(estimate=5), 400))
        with self.send("/export", {}, 200) as file:
            out = files(file.read())
        self.assertEqual([table(out["estimates.csv"])[0][k] for k in ("Status", "Total")], ["Open", "128.24"])
        self.assertEqual(len(table(out["estimate-items.csv"])), 2)


class Access(OnlineTest):
    def test_accountants_can_only_read_estimates(self):
        body = dict(estimate(), tax_rate=None, items=[dict(description="Work", code="4100", quantity="1", price="9")])
        self.assertEqual(self.owner.post(self.base + "/estimates", **body)[0], 201)
        reader = self.member("cpa@example.com", "accountant")
        self.assertEqual(reader.post(self.base + "/estimates", **dict(body, number="2"))[0], 403)
        self.owner.post(self.base + "/letterhead", **dict(name="Acme", address="", email="", phone="", payment=""))
        self.assertEqual(reader.post(self.base + "/estimate-pdf", estimate=1)[0], 200)
        self.assertIn("/estimates", [h["action"] for h in self.history()])


if __name__ == "__main__":
    unittest.main()
