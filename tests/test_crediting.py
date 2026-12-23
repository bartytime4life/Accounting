import unittest
from datetime import date

from src import app, bank, starters
from tests import test_invoice_pdf
from tests.test_online import OnlineTest


def document(**change):
    return dict(dict(kind="invoice", number="101", party="Birch", date="2026-01-05", due="2026-02-05", request_id="d", items=[
        dict(description="Repair", code="4100", quantity="3", price="33.33", taxable="tax_rate" in change),
        dict(description="Parts", code="4000", quantity="1", price="20")]), **change)


class Credits(unittest.TestCase):
    drawn = test_invoice_pdf.InvoicePdf.drawn

    def setUp(self):
        self.db = app.connect(":memory:")
        self.addCleanup(self.db.close)
        app.initialize(self.db, *starters.build("sole", "both"))
        self.seq = 0

    def send(self, path, body, status=201):
        reply = app.act(self.db, path, body)
        self.assertEqual(reply[1], status, reply[0])
        return reply[0]

    def credit(self, items, status=201, **more):
        self.seq += 1
        body = dict(document=1, date="2026-01-20", request_id=f"c{self.seq}", items=[dict(item=i, amount=a) for i, a in items])
        return self.send("/credits", dict(body, **more), status)

    def refused(self, items, message, **more):
        before = list(self.db.iterdump())
        self.assertIn(message, self.credit(items, 400, **more))
        self.assertEqual(list(self.db.iterdump()), before)

    def pay(self, amount, day="2026-01-10"):
        self.seq += 1
        self.send("/payments", dict(document=1, code="1000", date=day, amount=amount, request_id=f"p{self.seq}"))

    def balances(self):
        return {a["code"]: int(a["balance"]) for a in app.snapshot(self.db)["accounts"] if int(a["balance"])}

    def test_credit_lowers_an_unpaid_balance(self):
        self.send("/documents", document())
        self.credit([(1, "5")], reason="Damaged")
        self.assertEqual(self.balances(), {"1100": 11499, "4000": -1500, "4100": -9999})
        credit = app.snapshot(self.db)["documents"][0]["credits"][0]
        self.assertEqual((credit["cents"], credit["reason"], credit["refund"], credit["items"]), ("500", "Damaged", "0", [dict(item=1, cents="500")]))
        self.refused([(1, "15.01")], "left of “Parts”")
        self.assertIn("unpaid balance", self.send("/payments", dict(document=1, code="1000", date="2026-01-21", amount="115", request_id="x"), 400))
        self.pay("114.99", "2026-01-21")
        self.assertEqual(self.balances(), {"1000": 11499, "4000": -1500, "4100": -9999})

    def test_crediting_in_parts_returns_exactly_the_tax_charged(self):
        self.send("/tax-rates", dict(name="City", percent="8.25"))
        self.send("/documents", document(tax_rate=1))  # 99.99 taxed 8.25, plus 20.00 untaxed.
        for value in ("0.05", "33.33", "50", "16.61"):
            self.credit([(0, value)])
        self.credit([(1, "20")])
        self.assertEqual(self.balances(), {})
        credits = app.snapshot(self.db)["documents"][0]["credits"]
        self.assertEqual(sum(int(c["tax"]) for c in credits), 825)
        self.assertEqual([c["tax"] for c in credits], ["0", "275", "413", "137", "0"])
        self.refused([(1, "0.01")], "left of")

    def test_refund_is_a_separate_entry_that_matches_the_bank(self):
        self.send("/documents", document())
        self.pay("100")
        self.refused([(0, "50")], "code")
        self.refused([(0, "50")], "cash account", code="4100")
        self.refused([(0, "50")], "before the payment", code="1000", date="2026-01-09")
        self.credit([(0, "50")], code="1000")  # 19.99 was unpaid, so 30.01 goes back.
        self.assertEqual(self.balances(), {"1000": 6999, "4000": -2000, "4100": -4999})
        doc = app.snapshot(self.db)["documents"][0]
        self.assertEqual((doc["credits"][0]["refund"], doc["credits"][0]["refund_entry"]), ("3001", 4))
        bank.request(self.db, dict(code="1000", action="import", start="2026-01-01", end="2026-01-31", opening="0", ending="69.99",
                                   order="MDY", csv="Date,Memo,Amount\n01/10/2026,Deposit,100\n01/20/2026,Refund,-30.01"))
        bank.request(self.db, dict(code="1000", id=1, action="match", row=1, entry=2))
        bank.request(self.db, dict(code="1000", id=1, action="match", row=2, entry=4))
        bank.request(self.db, dict(code="1000", id=1, action="finish"))
        self.refused([(0, "1")], "reconciled", code="1000")
        self.credit([(0, "49.99"), (1, "20")], code="1000", date="2026-02-01")
        self.assertEqual(self.balances(), {})

    def test_vendor_credit(self):
        self.send("/documents", document(kind="bill", items=[dict(description="Paper", code="6100", quantity="1", price="40")]))
        self.pay("30")
        self.credit([(0, "15")], code="1000")
        self.assertEqual(self.balances(), {"1000": -2500, "6100": 2500})

    def test_invoice_from_before_ledger(self):
        self.send("/opening", dict(date="2025-12-31", offset="3000", lines=[], request_id="o", documents=[
            dict(kind="invoice", number="7", party="Birch", issued="2025-12-01", due="2026-01-15", amount="50")]))
        key = app.snapshot(self.db)["documents"][0]["id"]
        self.refused([(0, "10")], "account", document=key)
        self.refused([(0, "10")], "revenue or expense", document=key, account="1000")
        self.credit([(0, "10")], document=key, account="4100")
        self.assertEqual(self.balances(), {"1100": 4000, "3000": -5000, "4100": 1000})
        self.assertIn("A credit is recorded", self.send("/opening", dict(undo=True), 400))

    def test_refuses_what_makes_no_sense(self):
        self.send("/documents", document())
        for items, more, message in [([], {}, "at least one"), ([(0, "0")], {}, "positive"), ([(2, "1")], {}, "once"), ([(-1, "1")], {}, "once"),
                                     ([(True, "1")], {}, "once"), ([(0, "1"), (0, "1")], {}, "once"), ([(0, "1.005")], {}, "decimal"),
                                     ([(0, "1")], dict(date="2026-01-04"), "issue date"), ([(0, "1")], dict(date="2099-01-01"), "issue date"),
                                     ([(0, "1")], dict(document=9), "Unknown")]:
            with self.subTest(items=items, more=more):
                self.refused(items, message, **more)
        self.credit([(0, "1")])
        self.assertIn("Credit the rest", self.send("/void", dict(document=1, date="2026-01-21", request_id="v"), 400))
        self.send("/documents", document(number="102", request_id="e"))
        self.send("/void", dict(document=3, date="2026-01-21", request_id="v"))
        self.refused([(0, "1")], "void", document=3)
        self.send("/close", dict(through="2026-01-31"))
        self.refused([(0, "1")], "closed")

    def test_pdfs_show_credits(self):
        self.send("/letterhead", test_invoice_pdf.DETAILS)
        self.send("/documents", document())
        self.pay("50")
        self.credit([(1, "20")])
        words = self.drawn(1)[0]
        self.assertTrue({"Credits", "-$20.00", "-$50.00", "$49.99"} <= set(words), words)
        words = self.drawn(None, "/statement-pdf", contact=1, date=date.today().isoformat())[0]
        self.assertTrue({"PAID / CREDITED", "$70.00", "$49.99"} <= set(words), words)
        self.credit([(0, "99.99")], code="1000")
        self.assertIn("Credited", self.drawn(1)[0])
        self.assertIn("doesn't owe", self.send("/statement-pdf", dict(contact=1, date=date.today().isoformat()), 400))


class Access(OnlineTest):
    def test_accountants_cannot_credit(self):
        reader, writer = self.member("reader@example.com", "accountant"), self.member("writer@example.com", "bookkeeper")
        self.assertEqual(writer.post(self.base + "/documents", **document())[0], 201)
        body = dict(document=1, date="2026-01-20", request_id="c", items=[dict(item=0, amount="1")])
        self.assertEqual(reader.post(self.base + "/credits", **body)[0], 403)
        self.assertEqual(writer.post(self.base + "/credits", **body), (201, True))
        self.assertEqual(self.history()[0]["action"], "/credits")


if __name__ == "__main__":
    unittest.main()
