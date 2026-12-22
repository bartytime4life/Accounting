import re
import unittest
from datetime import date, timedelta

from src import app, invoice_pdf, starters
from tests.test_online import OnlineTest

DETAILS = dict(name="Acme Studio", address="1 Main St\nTulsa, OK", email="pay@example.com", phone="", payment="Checks to Acme Studio.\n\nThank you.")


def bill(number="1", count=1, **more):
    return dict(dict(kind="invoice", number=number, party="Birch", date="2026-01-02", due="2026-02-01", request_id="d" + number,
                     items=[dict(description="Design work", code="4100", quantity="2", price="50.25", taxable="tax_rate" in more)] * count), **more)


class InvoicePdf(unittest.TestCase):
    def setUp(self):
        self.db = app.connect(":memory:")
        self.addCleanup(self.db.close)
        app.initialize(self.db, *starters.build("sole", "services"))

    def send(self, path, body, status=201):
        reply = app.act(self.db, path, body)
        self.assertEqual(reply[1], status, reply[0])
        return reply[0]

    def key(self, number="1"):
        return next(d["id"] for d in app.snapshot(self.db)["documents"] if d["number"] == number)

    def drawn(self, key, path="/invoice-pdf", **body):
        """The words on the page, as well as the PDF itself."""
        words, original = [], invoice_pdf.Canvas

        class Spy(original):
            def drawString(self, x, y, text, *more):
                words.append(text)
                return super().drawString(x, y, text, *more)

            def drawRightString(self, x, y, text, *more):
                words.append(text)
                return super().drawRightString(x, y, text, *more)
        invoice_pdf.Canvas = Spy
        try:
            content = self.send(path, body or dict(document=key), 200)
        finally:
            invoice_pdf.Canvas = original
        self.assertTrue(content.startswith(b"%PDF-"))
        return words, len(re.findall(rb"/Type\s*/Page\b", content))

    def test_shows_what_the_customer_owes(self):
        self.send("/tax-rates", dict(name="City", percent="8.25"))
        self.send("/contacts", dict(kind="customer", name="Birch", address="9 Oak Ave", email="b@example.com"))
        self.send("/documents", bill(tax_rate=1))
        self.assertIn("business details", self.send("/invoice-pdf", dict(document=self.key()), 400))
        self.send("/letterhead", DETAILS)
        words, pages = self.drawn(self.key())
        for text in ("Acme Studio", "Tulsa, OK", "Birch", "9 Oak Ave", "January 2, 2026", "February 1, 2026", "$50.25", "$100.50", "City (8.25%)",
                     "$8.29", "$108.79", "Checks to Acme Studio."):
            self.assertIn(text, words)
        self.assertEqual(pages, 1)
        self.send("/payments", dict(document=self.key(), code="1000", date="2026-01-03", amount="100", request_id="p"))
        self.assertTrue({"-$100.00", "$8.79"} <= set(self.drawn(self.key())[0]))
        self.send("/payments", dict(document=self.key(), code="1000", date="2026-01-03", amount="8.79", request_id="q"))
        words = self.drawn(self.key())[0]
        self.assertTrue({"Paid", "$0.00"} <= set(words))
        self.assertNotIn("Checks to Acme Studio.", words)

    def test_void_long_and_wide_invoices(self):
        self.send("/letterhead", dict(DETAILS, name="W" * 100, address="W" * 300, payment="pay\n" * 150))
        long = [dict(description="W" * 200, code="4100", quantity="999999", price="100", taxable=False)] * 80
        self.send("/documents", bill("N" * 40, party="W" * 100, items=long))
        words, pages = self.drawn(self.key("N" * 40))
        self.assertGreater(pages, 5)
        self.assertEqual(words.count("$99,999,900.00"), 80)
        self.assertEqual(words.count("pay"), 150)
        self.send("/documents", bill("2"))
        self.send("/void", dict(document=self.key("2"), date="2026-01-05", request_id="v"))
        self.assertTrue({"Void", "$0.00"} <= set(self.drawn(self.key("2"))[0]))

    def test_carried_over_invoices_keep_their_own_date(self):
        self.send("/letterhead", DETAILS)
        self.send("/opening", dict(date="2025-12-31", offset="3000", lines=[], request_id="o", documents=[
            dict(kind="invoice", number="7", party="Birch", issued="2025-12-01", due="2026-01-15", amount="50")]))
        words = self.drawn(self.key("7"))[0]
        self.assertTrue({"December 1, 2025", "Unpaid balance brought forward", "$50.00"} <= set(words), words)
        self.assertNotIn("December 31, 2025", words)

    def test_statement_lists_only_what_is_still_owed(self):
        today = date.today()

        def ago(days):
            return (today - timedelta(days=days)).isoformat()
        self.send("/letterhead", DETAILS)
        self.send("/opening", dict(date=ago(100), offset="3000", lines=[], request_id="o", documents=[
            dict(kind="invoice", number="OLD", party="Birch", issued=ago(150), due=ago(100), amount="50")]))
        self.send("/contacts", dict(kind="customer", name="Birch Ltd", address="9 Oak Ave", id=1))
        for number, days in (("DUE", 0), ("LATE1", 1), ("PART", 60), ("PAID", 60), ("VOID", 60)):
            self.send("/documents", bill(number, party="Birch Ltd", date=ago(90), due=ago(days)))
        self.send("/documents", bill("OTHER", party="Elm", date=ago(90), due=ago(0)))
        self.send("/payments", dict(document=self.key("PART"), code="1000", date=ago(0), amount="0.50", request_id="p"))
        self.send("/payments", dict(document=self.key("PAID"), code="1000", date=ago(0), amount="100.50", request_id="q"))
        self.send("/void", dict(document=self.key("VOID"), date=ago(0), request_id="v"))
        words = self.drawn(None, "/statement-pdf", contact=1, date=ago(0))[0]
        for text in ("Birch Ltd", "9 Oak Ave", "OLD", "DUE", "LATE1", "PART", "1 day late", "60 days late", "100 days late",
                     invoice_pdf.short_date(ago(150)), "$351.00", "Checks to Acme Studio."):
            self.assertIn(text, words)
        self.assertFalse({"VOID", "OTHER"} & set(words))
        self.assertEqual(words.count("PAID"), 1)  # The column heading.
        start = words.index("NOT DUE YET")
        self.assertEqual(words[start + 1:start + 10:2], ["$100.50", "$100.50", "$100.00", "$0.00", "$50.00"])

    def test_statement_refuses_what_it_cannot_show(self):
        today = date.today().isoformat()
        self.assertIn("business details", self.send("/statement-pdf", dict(contact=1, date=today), 400))
        self.send("/letterhead", DETAILS)
        self.send("/contacts", dict(kind="customer", name="Birch"))
        self.send("/contacts", dict(kind="vendor", name="Paper Co"))
        self.assertIn("doesn't owe", self.send("/statement-pdf", dict(contact=1, date=today), 400))
        self.send("/documents", bill())
        for contact, day in ((2, today), (99, today), ("1", today), (None, today), (True, today), (2**70, today),
                             (1, "2020-01-01"), (1, "soon"), (1, None)):
            with self.subTest((contact, day)):
                self.send("/statement-pdf", dict(contact=contact, date=day), 400)
        self.send("/statement-pdf", [], 400)

    def test_long_statement(self):
        self.send("/letterhead", dict(DETAILS, name="W" * 100))
        for i in range(60):
            self.send("/documents", bill(f"{i:02}" + "W" * 38, party="W" * 100))
        words, pages = self.drawn(None, "/statement-pdf", contact=1, date=date.today().isoformat())
        self.assertGreater(pages, 3)
        self.assertEqual(words.count("$100.50"), 120)
        self.assertEqual(words.count("$6,030.00"), 2)

    def test_only_real_invoices_and_valid_details(self):
        self.send("/letterhead", DETAILS)
        self.send("/documents", bill("B", kind="bill", items=[dict(description="x", code="6000", quantity="1", price="1")]))
        for key in (self.key("B"), 999, "1", None, True, 2**70):
            with self.subTest(key):
                self.send("/invoice-pdf", dict(document=key), 400)
        self.send("/invoice-pdf", [], 400)
        for change in (dict(name=" "), dict(email="nope"), dict(payment="x" * 601), dict(address=5)):
            with self.subTest(change):
                self.send("/letterhead", dict(DETAILS, **change), 400)
        self.assertEqual(app.snapshot(self.db)["letterhead"], DETAILS)


class Access(OnlineTest):
    def test_accountants_can_download_but_not_change_details(self):
        self.assertEqual(self.owner.post(self.base + "/letterhead", **DETAILS), (201, True))
        self.assertEqual(self.owner.post(self.base + "/documents", **bill())[0], 201)
        key = self.owner.get(self.base + "/books")[1]["documents"][0]["id"]
        reader = self.member("cpa@example.com", "accountant")
        self.assertEqual(reader.post(self.base + "/letterhead", **DETAILS)[0], 403)
        status, content = reader.post(self.base + "/invoice-pdf", document=key)
        self.assertEqual((status, content[:5], reader.headers["Content-Type"]), (200, b"%PDF-", "application/pdf"))
        contact, today = self.owner.get(self.base + "/books")[1]["contacts"][0]["id"], date.today().isoformat()
        self.assertEqual(reader.post(self.base + "/statement-pdf", contact=contact, date=today)[0], 200)
        self.assertEqual(self.join("y@example.com").post(self.base + "/statement-pdf", contact=contact, date=today)[0], 404)
        self.assertEqual(self.join("x@example.com").post(self.base + "/invoice-pdf", document=key)[0], 404)
        self.assertTrue(any(h["action"] == "/letterhead" for h in self.history()))


if __name__ == "__main__":
    unittest.main()
