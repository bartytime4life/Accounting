import re
import unittest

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

    def drawn(self, key):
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
            content = self.send("/invoice-pdf", dict(document=key), 200)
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
        self.assertEqual(self.join("x@example.com").post(self.base + "/invoice-pdf", document=key)[0], 404)
        self.assertTrue(any(h["action"] == "/letterhead" for h in self.history()))


if __name__ == "__main__":
    unittest.main()
