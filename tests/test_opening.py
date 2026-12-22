import sqlite3
import unittest

from src import app, bank, opening, starters


def line(code, debit="", credit=""):
    return dict(code=code, debit=debit, credit=credit)


def unpaid(kind, number, value, **more):
    return dict(dict(kind=kind, number=number, party="Example", issued="2025-12-01", due="2026-01-15", amount=value), **more)


class Opening(unittest.TestCase):
    def setUp(self):
        self.db = app.connect(":memory:")
        self.addCleanup(self.db.close)
        app.initialize(self.db, *starters.build("corporation", "both"))
        self.request = dict(date="2025-12-31", request_id="open",
                            lines=[line("1000", "900"), line("1500", "300"), line("2500", "", "400"), line("3200", "", "850.50")],
                            documents=[unpaid("invoice", "7", "100.50"), unpaid("bill", "B1", "50")])

    def balances(self):
        books = app.snapshot(self.db)
        for entry in books["entries"]:
            self.assertEqual(sum(int(l["cents"]) for l in entry["lines"]), 0)
        return {a["code"]: int(a["balance"]) for a in books["accounts"] if int(a["balance"])}

    def test_trial_balance_with_unpaid_documents(self):
        app.save(self.db, "/opening", self.request)
        self.assertEqual(self.balances(), {"1000": 90000, "1100": 10050, "1500": 30000,
                                           "2000": -5000, "2500": -40000, "3200": -85050})
        books = app.snapshot(self.db)
        self.assertEqual(books["opening"], dict(day="2025-12-31", entries=3))
        self.assertTrue(all(e["opening"] for e in books["entries"]))
        self.assertEqual({d["number"]: d["total"] for d in books["documents"]}, {"7": "10050", "B1": "5000"})
        document = next(d["id"] for d in books["documents"] if d["number"] == "7")
        app.save(self.db, "/payments", dict(document=document, code="1000", date="2026-01-10", amount="100.50", request_id="p"))
        self.assertNotIn("1100", self.balances())
        with self.assertRaisesRegex(ValueError, "payment"):
            app.save(self.db, "/opening", dict(undo=True))
        with self.assertRaisesRegex(ValueError, "already"):
            app.save(self.db, "/opening", dict(self.request, request_id="again"))

    def test_difference_needs_a_chosen_equity_account(self):
        self.request["lines"][3] = line("3000", "", "100")
        for offset in (None, "1000", "3900", "nope"):
            with self.subTest(offset), self.assertRaisesRegex(ValueError, r"\$750\.50 more debits"):
                app.save(self.db, "/opening", dict(self.request, offset=offset))
        self.assertEqual(self.balances(), {})
        app.save(self.db, "/opening", dict(self.request, offset="3200"))
        self.assertEqual((self.balances()["3000"], self.balances()["3200"]), (-10000, -75050))

    def test_only_documents(self):
        app.save(self.db, "/opening", dict(self.request, lines=[], offset="3200", documents=[unpaid("bill", "1", "20")]))
        self.assertEqual(self.balances(), {"2000": -2000, "3200": 2000})
        app.save(self.db, "/opening", dict(undo=True))
        app.save(self.db, "/opening", dict(self.request, lines=[], request_id="two",
                                           documents=[unpaid("bill", "1", "20"), unpaid("invoice", "1", "20")]))
        self.assertEqual(self.balances(), {"1100": 2000, "2000": -2000})

    def test_undo_removes_everything_and_allows_correction(self):
        app.save(self.db, "/opening", self.request)
        app.save(self.db, "/opening", dict(undo=True))
        books = app.snapshot(self.db)
        self.assertEqual((books["entries"], books["documents"], books["opening"]), ([], [], None))
        app.save(self.db, "/opening", self.request)
        with self.assertRaises(ValueError):
            app.save(self.db, "/opening", dict(self.request, undo="yes"))

    def test_undo_stops_when_reconciled(self):
        app.save(self.db, "/opening", self.request)
        statement = dict(code="1000", id=1)
        bank.request(self.db, dict(statement, action="import", start="2026-01-01", end="2026-01-31", opening="900",
                                   ending="900", order="MDY", csv="Date,Description,Amount\n"))
        bank.request(self.db, dict(statement, action="opening", entry=1))
        with self.assertRaisesRegex(ValueError, "reconciliation"):
            app.save(self.db, "/opening", dict(undo=True))
        bank.request(self.db, dict(statement, action="finish"))

    def test_rejects_bad_requests_without_changes(self):
        for change in [dict(date="9999-01-01"), dict(date="bad"), dict(lines=None), dict(lines=[], documents=[]),
                       dict(lines=[line("1100", "5")]), dict(lines=[line("1000", "5", "5")]), dict(lines=[line("1000")]),
                       dict(lines=[line("8888", "5")]), dict(lines=[line("1000", "5"), line("1000", "", "5")]),
                       dict(documents=[unpaid("invoice", "7", "0")]), dict(documents=[unpaid("other", "7", "5")]),
                       dict(documents=[unpaid("invoice", "7", "5", issued="2026-01-01")]),
                       dict(documents=[unpaid("invoice", "7", "5", due="2025-11-01")])]:
            with self.subTest(change), self.assertRaises(ValueError):
                app.save(self.db, "/opening", dict(self.request, **change))
        with self.assertRaises(sqlite3.IntegrityError):
            app.save(self.db, "/opening", dict(self.request, offset="3200", documents=[unpaid("invoice", "7", "5")] * 2))
        self.assertEqual(self.balances(), {})
        app.save(self.db, "/entries", dict(date="2025-12-31", description="Earlier", request_id="e",
                                           lines=[line("1000", "1"), line("4000", "", "1")]))
        with self.assertRaisesRegex(ValueError, "before"):
            app.save(self.db, "/opening", self.request)

    def test_older_books_gain_the_clearing_account(self):
        db = app.connect(":memory:")
        self.addCleanup(db.close)
        app.initialize(db)
        app.save(db, "/opening", dict(self.request, lines=[], offset="3000"))
        self.assertIn(opening.CLEARING, [a["code"] for a in app.snapshot(db)["accounts"]])


class Starters(unittest.TestCase):
    def test_every_combination_opens(self):
        for kind in starters.KINDS:
            for sells in starters.SELLS:
                with self.subTest(kind=kind, sells=sells):
                    db = app.connect(":memory:")
                    self.addCleanup(db.close)
                    app.initialize(db, *starters.build(kind, sells, ["Ann", "Bo"]))
                    accounts = {a["code"]: a for a in app.snapshot(db)["accounts"]}
                    self.assertLessEqual({"1000", "1010", "1100", "2000", "3000", "3900"}, set(accounts))
                    self.assertEqual("1200" in accounts, sells != "services")
                    self.assertEqual([c for c, a in accounts.items() if a["role"] == "Review"], [])
                    self.assertEqual({c for c, a in accounts.items() if a["role"] == "Cash"}, {"1000", "1010", "1050"})

    def test_partners(self):
        names = [n for _, n, _ in starters.build("partnership", "goods", [" Ann  Lee", "Bo"])[0]]
        self.assertIn("Ann Lee · Capital", names)
        self.assertIn("Bo · Draws", names)
        for partners in (None, ["Ann"], ["Ann", "ann"], ["Ann", ""], ["Ann", 5], ["x"] * 21):
            with self.subTest(partners), self.assertRaises(ValueError):
                starters.build("partnership", "goods", partners)
        for args in (("llc", "goods"), ("sole", None), ([], "goods")):
            with self.assertRaises(ValueError):
                starters.build(*args)
