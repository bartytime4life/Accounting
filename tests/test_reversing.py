from src import app, exporting
from tests.test_sorting import Books


class Reversing(Books):
    def pay(self, *documents, amount="50", day="2026-01-05", code="1000", **more):
        self.send("/payments", dict(applies=[dict(document=d, amount=amount) for d in documents], code=code, date=day, **more))
        return self.db.execute("SELECT max(id) FROM journal").fetchone()[0]

    def entry(self, value="9", day="2026-01-03"):
        self.send("/entries", dict(date=day, description="Rent", lines=[dict(code="6000", debit=value, credit=""), dict(code="1000", debit="", credit=value)]))
        return self.db.execute("SELECT max(id) FROM journal").fetchone()[0]

    def balance(self, code):
        return next(a["balance"] for a in app.snapshot(self.db)["accounts"] if a["code"] == code)

    def no(self, entry, message, day="2026-01-06"):
        before = list(self.db.iterdump())
        self.assertIn(message, self.send("/reverse", dict(entry=entry, date=day), 400))
        self.assertEqual(list(self.db.iterdump()), before)

    def test_a_payment_can_be_undone_and_recorded_again(self):
        one, two = self.document("invoice", "101", "50"), self.document("invoice", "102", "50")
        paid = self.pay(one, two, reference="44")
        self.send("/reverse", dict(entry=paid, date="2026-01-05"))
        books = app.snapshot(self.db)
        self.assertEqual([d["payments"] for d in books["documents"]], [[], []])
        self.assertEqual([(p["document"], p["cents"], p["reversal"]) for p in books["undone"]], [(one, "5000", paid + 1), (two, "5000", paid + 1)])
        self.assertEqual((self.balance("1000"), self.balance("1100")), ("0", "10000"))
        self.pay(one, reference="44")  # The same check number works again.
        self.send("/void", dict(document=two, date="2026-01-06"))
        self.no(paid, "already reversed")
        self.no(paid + 1, "already reversed")
        with exporting.books(self.db) as found:
            self.assertTrue(found.read(2))

    def test_a_reversed_entry_cancels_out(self):
        key = self.entry()
        self.send("/reverse", dict(entry=key, date="2026-01-04"))
        self.assertEqual((self.balance("1000"), self.balance("6000")), ("0", "0"))
        self.assertEqual(app.snapshot(self.db)["reversals"], [dict(id=key + 1, entry=key)])

    def test_refuses_what_is_corrected_elsewhere(self):
        invoice = self.document("invoice", "101", "50")
        self.no(invoice, "invoice or bill")
        self.no(99, "Unknown")
        self.no(True, "Unknown")
        key = self.entry()
        self.no(key, "on or after", "2026-01-02")
        self.no(key, "on or after", "2099-01-02")
        paid = self.pay(invoice)
        self.send("/credits", dict(document=invoice, date="2026-01-06", code="1000", items=[dict(item=0, amount="20")]))
        self.no(paid, "refunded")
        self.send("/close", dict(through="2026-01-10"))
        self.no(key, "closed")

    def test_the_bank_statement_ignores_a_mistake_once_it_is_reversed(self):
        wrong = self.entry("90")
        right = self.entry("9")
        self.load(("01/05/2026", "Landlord", -9))
        self.bank("match", row=1, entry=right)
        self.no(right, "matched")
        self.assertEqual(self.bank("state")["detail"]["payments"], "-9000")
        self.send("/reverse", dict(entry=wrong, date="2026-01-04"))
        found = self.bank("state")["detail"]
        self.assertEqual((found["payments"], found["deposits"], found["ready"], found["book"]), ("0", "0", True, "-900"))
        self.assertEqual([l["id"] for l in found["ledger"]], [right])
        self.assertEqual(self.bank("match", 400, row=1, entry=wrong), "Choose an available entry on this account.")

    def test_a_reversal_after_the_statement_leaves_both_until_the_next(self):
        wrong = self.entry("90")
        self.load(("01/05/2026", "Sale", 9))
        self.bank("sort", items=[dict(row=1, code="4100")])
        self.bank("finish")
        self.no(wrong, "reconciled", "2026-01-20")
        self.send("/reverse", dict(entry=wrong, date="2026-02-02"))
        self.assertEqual(self.bank("state")["detail"]["payments"], "-9000")
        self.load(("02/05/2026", "Sale", 5), month="02", opening="9")
        self.bank("sort", key=2, items=[dict(row=2, code="4100")])
        found = self.bank("state", key=2)["detail"]
        self.assertEqual((found["payments"], found["deposits"], found["ready"]), ("0", "0", True))

    def test_a_reversed_entry_cannot_be_linked_as_a_payment(self):
        invoice = self.document("invoice", "101", "50")
        self.send("/entries", dict(date="2026-01-03", description="Check", lines=[dict(code="1000", debit="50", credit=""), dict(code="1100", debit="", credit="50")]))
        key = self.db.execute("SELECT max(id) FROM journal").fetchone()[0]
        self.send("/reverse", dict(entry=key, date="2026-01-03"))
        self.assertIn("unused", self.send("/payments", dict(document=invoice, existing=key), 400))
