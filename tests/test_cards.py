import unittest

from src import app
from tests.test_sorting import Books, lines


class Cards(Books):
    def bank(self, action, status=200, key=1, code="2100", **more):
        return self.send("/bank", dict(more, code=code, action=action, id=key), status)

    def statement(self, *rows, opening="100", ending="150", **more):
        return dict(dict(start="2026-01-01", end="2026-01-31", opening=opening, ending=ending, order="MDY", csv=lines(*rows)), **more)

    def balance(self, code):
        return next(a["balance"] for a in app.snapshot(self.db)["accounts"] if a["code"] == code)

    def test_charges_point_down_whichever_way_the_file_does(self):
        negative = (("01/05/2026", "Shell", -90), ("01/06/2026", "Payment thank you", 40))
        positive = tuple((d, m, -n) for d, m, n in negative)
        for rows in (negative, positive):
            seen = self.bank("preview", **self.statement(*rows))
            self.assertEqual(([r["cents"] for r in seen["rows"]], seen["gap"]), (["-9000", "4000"], "0"))
        # When the balances can't tell, most transactions on a card are charges.
        level = (("01/05/2026", "Shell", 10), ("01/06/2026", "Cafe", 30), ("01/07/2026", "Payment", -40))
        self.assertEqual([r["cents"] for r in self.bank("preview", **self.statement(*level, ending="100"))["rows"]], ["-1000", "-3000", "4000"])
        self.assertNotEqual(self.bank("preview", **self.statement(*negative, ending="151"))["gap"], "0")

    def test_a_month_on_a_card(self):
        self.send("/entries", dict(date="2025-12-15", description="Before", lines=[dict(code="6100", debit="100", credit=""), dict(code="2100", debit="", credit="100")]))
        bill = self.document("bill", "B1", "60", "Oak")
        self.document("invoice", "9", "40")
        self.bank("import", **self.statement(("01/05/2026", "Shell", 30), ("01/06/2026", "Oak", 60), ("01/07/2026", "Payment", -40)))
        self.bank("opening", entry=1)
        waiting = self.bank("waiting")
        self.assertEqual([(r["document"], len(r["documents"])) for r in waiting], [(None, 1), (bill, 1), (None, 0)])
        self.bank("sort", items=[dict(row=1, code="6600"), dict(row=2, document=bill), dict(row=3, code="1000")])
        self.assertTrue(self.bank("state")["detail"]["ready"])
        self.bank("finish")
        self.assertEqual([self.balance(c) for c in ("2100", "2000", "6600", "1000")], ["-15000", "0", "3000", "-4000"])
        self.assertIn("previous ending balance", self.bank("import", 400, **self.statement(start="2026-02-01", end="2026-02-28", opening="-150")))
        self.bank("import", **self.statement(("02/01/2026", "Shell", 5), start="2026-02-01", end="2026-02-28", opening="150", ending="155"))
        # The payment is waiting on the bank account's own statement.
        self.bank("import", code="1000", **self.statement(("01/08/2026", "CARD PAYMENT", -40), opening="40", ending="0"))
        [row] = self.bank("waiting", code="1000", key=3)
        self.assertTrue(row["posted"])

    def test_only_accounts_with_statements(self):
        for code in ("2000", "2200", "3000", "6000", "", None, 2100):
            self.assertIn("bank or credit card", self.bank("state", 400, code=code))

    def test_cards_pay_bills_but_not_invoices(self):
        for kind, code, status in (("bill", "2100", 201), ("bill", "2000", 400), ("bill", "2200", 400), ("invoice", "2100", 400)):
            key = self.document(kind, f"{kind}{code}", "10", "Oak")
            self.send("/payments", dict(document=key, code=code, date="2026-01-09", amount="10"), status)



if __name__ == "__main__":
    unittest.main()
