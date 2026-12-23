import unittest

from src import app, sorting, starters
from tests.test_online import OnlineTest


def lines(*rows):
    return "Date,Memo,Amount\n" + "\n".join(",".join(map(str, r)) for r in rows)


class Books(unittest.TestCase):
    def setUp(self):
        self.db = app.connect(":memory:")
        self.addCleanup(self.db.close)
        app.initialize(self.db, *starters.build("sole", "both"))
        self.seq = 0

    def send(self, path, body, status=201):
        self.seq += 1
        reply = app.act(self.db, path, dict(dict(request_id=f"r{self.seq}"), **body))
        self.assertEqual(reply[1], status, reply[0])
        return reply[0]

    def bank(self, action, status=200, key=1, **more):
        return self.send("/bank", dict(more, code="1000", action=action, id=key), status)

    def load(self, *rows, month="01", opening="0"):
        total = sum(round(r[2] * 100) for r in rows) + round(float(opening) * 100)
        self.bank("import", start=f"2026-{month}-01", end=f"2026-{month}-{31 if month == '01' else 28}", opening=opening, ending=f"{total / 100:.2f}", order="MDY", keep=True, csv=lines(*rows))

    def refused(self, items, message):
        before = list(self.db.iterdump())
        self.assertIn(message, self.bank("sort", 400, items=items))
        self.assertEqual(list(self.db.iterdump()), before)

    def document(self, kind, number, price, party="Birch", day="2026-01-02"):
        code = "4100" if kind == "invoice" else "6100"
        self.send("/documents", dict(kind=kind, number=number, party=party, date=day, due="2026-02-01",
                                     items=[dict(description="Work", code=code, quantity="1", price=price)]))
        return self.db.execute("SELECT max(id) FROM documents").fetchone()[0]


class Sorting(Books):
    def test_a_month_becomes_entries_that_reconcile(self):
        invoice, bill = self.document("invoice", "101", "500"), self.document("bill", "B1", "80", "Oak")
        self.load(("01/05/2026", "SHELL OIL 5744 AUSTIN TX", -40.25), ("01/06/2026", "Mobile deposit", 500), ("01/07/2026", "CHECK 1044", -80),
                  ("01/08/2026", "Owner draw", -100))
        self.assertEqual(app.snapshot(self.db)["bank"], [dict(code="1000", waiting=4)])
        waiting = self.bank("waiting")
        self.assertEqual([(r["code"], r["document"]) for r in waiting], [(None, None), (None, invoice), (None, bill), (None, None)])
        self.bank("sort", items=[dict(row=1, code="6100"), dict(row=2, document=invoice), dict(row=3, document=bill), dict(row=4, code="3100")])
        state = self.bank("state")["detail"]
        self.assertTrue(state["ready"])
        self.bank("finish")
        books = app.snapshot(self.db)
        self.assertEqual(books["bank"], [])
        self.assertEqual({d["number"]: [p["cents"] for p in d["payments"]] for d in books["documents"]}, {"101": ["50000"], "B1": ["8000"]})
        self.assertEqual({a["code"]: a["balance"] for a in books["accounts"] if a["code"] in ("1100", "2000", "4100", "6100", "3100")},
                         {"1100": "0", "2000": "0", "4100": "-50000", "6100": "12025", "3100": "10000"})

    def test_suggests_what_was_used_last_time(self):
        self.load(("01/05/2026", "SHELL OIL 5744 AUSTIN TX", -40), ("01/06/2026", "CHECK 1044", -80), ("01/07/2026", "Zelle payment to John Smith JPM99a1", -30),
                  ("01/08/2026", "STRIPE TRANSFER ST-A1B2", 90))
        self.bank("sort", items=[dict(row=1, code="6100"), dict(row=2, code="6000"), dict(row=3, code="6200"), dict(row=4, code="4100")])
        self.bank("finish")
        self.load(("02/05/2026", "SHELL OIL 9 DALLAS TX", -22), ("02/06/2026", "CHECK 1045", -81), ("02/07/2026", "Zelle payment to Mary Jones JPM99b7", -31),
                  ("02/08/2026", "Zelle payment to John Smith JPM77", -32), ("02/09/2026", "STRIPE TRANSFER ST-C3", -5), ("02/10/2026", "Stripe transfer ST-D4", 6),
                  month="02", opening="-60")
        self.assertEqual([r["code"] for r in self.bank("waiting", key=2)], ["6100", None, None, "6200", None, "4100"])

    def test_leaves_doubtful_ones_to_the_person(self):
        self.document("invoice", "1", "50"), self.document("invoice", "2", "50"), self.document("invoice", "3", "75", day="2026-01-20")
        self.document("invoice", "4", "60", day="2026-01-01")
        self.send("/entries", dict(date="2026-01-03", description="Rent", lines=[dict(code="6000", debit="9", credit=""), dict(code="1000", debit="", credit="9")]))
        self.load(("01/05/2026", "Deposit", 50), ("01/06/2026", "Deposit", 75), ("01/07/2026", "Landlord", -9), ("01/08/2026", "Deposit", 60), ("01/09/2026", "Deposit", 60))
        rows = self.bank("waiting")
        self.assertEqual([r["document"] is None for r in rows], [True, True, True, False, True])
        self.assertEqual([r["posted"] for r in rows], [False, False, True, False, False])
        self.assertEqual([[d["number"] for d in r["documents"]] for r in rows][:3], [["1", "2", "4"], [], []])

    def test_refuses_the_whole_set_when_one_is_wrong(self):
        invoice, bill = self.document("invoice", "101", "50"), self.document("bill", "B1", "20")
        self.load(("01/05/2026", "One", 30), ("01/06/2026", "Two", 30), ("01/07/2026", "Three", -20))
        good = dict(row=1, code="4100")
        for bad, message in ((dict(row=2, code="1000"), "another account"), (dict(row=2, code="1100"), "another account"), (dict(row=2, code="9999"), "another account"),
                             (dict(row=2, code=""), "valid code"), (dict(row=9, code="4100"), "already matched"), (good, "already matched"), ("x", "already matched"),
                             (dict(row=True, code="4100"), "already matched"), (dict(row=2, document=bill), "unpaid invoice"), (dict(row=2, document="1"), "unpaid invoice"),
                             (dict(row=3, document=invoice), "unpaid bill"), (dict(row=2, document=2**70), "unpaid invoice")):
            with self.subTest(bad=bad):
                self.refused([good, bad], message)
        self.refused([dict(row=1, document=invoice), dict(row=2, document=invoice)], "unpaid balance")
        self.refused([], "Choose 1–500")
        self.bank("sort", items=[good])
        self.refused([good], "already matched")
        self.send("/close", dict(through="2026-01-06"))
        self.refused([dict(row=3, code="6100"), dict(row=2, code="4100")], "2026-01-06 · Two")

    def test_reads_who_a_transaction_is_with(self):
        self.assertEqual([sorting.key(m) for m in ("CHECKCARD 0105 STARBUCKS #1234", "MCDONALD'S F3321", "Check 12", "AMZN Mktp US*RT4G99", "Ünal & Söhne")],
                         ["starbucks", "mcdonalds", "", "amzn mktp us", "ünal söhne"])


class Access(OnlineTest):
    def test_accountants_cannot_sort(self):
        self.owner.post(self.base + "/bank", code="1000", action="import", start="2026-01-01", end="2026-01-31", opening="0", ending="5", order="MDY",
                        csv=lines(("01/05/2026", "Sale", 5)))
        sort = dict(code="1000", action="sort", id=1, request_id="s", items=[dict(row=1, code="4100")])
        self.assertEqual(self.member("cpa@example.com", "accountant").post(self.base + "/bank", **sort)[0], 403)
        self.assertEqual(self.owner.post(self.base + "/bank", **sort), (200, True))
        self.assertEqual(self.history()[0]["action"], "/bank/sort")


if __name__ == "__main__":
    unittest.main()
