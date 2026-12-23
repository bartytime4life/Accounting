import unittest
from datetime import date, timedelta

from src import app, repeating
from tests.test_online import OnlineTest


def invoice(**change):
    return dict(dict(kind="invoice", number="101", party="Cafe", date="2026-01-31", due="2026-02-14", request_id="i", items=[
        dict(description="Cleaning", code="4100", quantity="2", price="50.05", taxable="tax_rate" in change),
        dict(description="Supplies", code="4000", quantity="1", price="9")]), **change)


class Repeating(unittest.TestCase):
    def setUp(self):
        self.db = app.connect(":memory:")
        self.addCleanup(self.db.close)
        app.initialize(self.db)
        self.send("/tax-rates", dict(name="City", percent="8.25"))
        self.send("/documents", invoice(tax_rate=1))
        self.begin = dict(action="start", document=1, every="month", next="2026-02-28", terms=14)
        self.seq = 0

    def send(self, path, body, status=201):
        reply = app.act(self.db, path, body)
        self.assertEqual(reply[1], status, reply[0])
        return reply[0]

    def refused(self, body, message):
        before = list(self.db.iterdump())
        self.assertIn(message, self.send("/repeats", body, 400))
        self.assertEqual(list(self.db.iterdump()), before)

    def post(self, *invoices):
        self.seq += 1
        return dict(action="post", request_id=f"r{self.seq}", invoices=[
            dict(id=i, next=day, date=day, number=number) for i, day, number in invoices])

    def test_dates(self):
        days = ["2027-10-31"]
        for _ in range(4):
            days.append(repeating.after(days[-1], "month", 31))
        self.assertEqual(days[1:], ["2027-11-30", "2027-12-31", "2028-01-31", "2028-02-29"])
        self.assertEqual([repeating.after("2028-02-29", e, 29) for e in ("year", "quarter", "week", "2 weeks")],
                         ["2029-02-28", "2028-05-29", "2028-03-07", "2028-03-14"])
        self.assertEqual(repeating.after("2026-12-05", "month", 5), "2027-01-05")

    def test_posts_a_copy_and_moves_on(self):
        self.send("/repeats", dict(self.begin, next="2026-03-31", last="2026-05-15"))
        books = app.snapshot(self.db)
        original = books["documents"][0]
        self.assertEqual(len(books["entries"]), 1)
        self.assertEqual(books["repeats"][0]["total"], original["total"])
        self.send("/repeats", self.post((1, "2026-03-31", "102")))
        books = app.snapshot(self.db)
        copy = next(d for d in books["documents"] if d["number"] == "102")
        self.assertEqual((copy["day"], copy["due"], books["repeats"][0]["next"]), ("2026-03-31", "2026-04-14", "2026-04-30"))
        for key in ("total", "tax", "tax_name", "tax_rate", "contact"):
            self.assertEqual(copy[key], original[key])
        same = [[{k: v for k, v in i.items() if k != "document"} for i in d["items"]] for d in (copy, original)]
        self.assertEqual(*same)
        self.refused(self.post((1, "2026-03-31", "103")), "already posted")
        self.send("/repeats", self.post((1, "2026-04-30", "103")))
        self.assertEqual(app.snapshot(self.db)["repeats"], [])  # The next would be after the last date.
        self.assertEqual(self.db.execute("SELECT count(*) FROM repeat_items").fetchone()[0], 0)

    def test_posts_all_or_none(self):
        self.send("/repeats", self.begin)
        self.send("/documents", invoice(number="201", party="Gym", request_id="g"))
        self.send("/repeats", dict(self.begin, document=2))
        self.refused(self.post((1, "2026-02-28", "102"), (2, "2026-02-28", "102")), "Gym: Invoice number 102 is already used")
        self.refused(self.post((1, "2026-02-28", "102"), (1, "2026-02-28", "103")), "already posted")
        self.send("/close", dict(through="2026-02-28"))
        self.refused(self.post((1, "2026-02-28", "102")), "Cafe: The books are closed")
        moved = self.post((1, "2026-02-28", "102"), (2, "2026-02-28", "103"))
        for item in moved["invoices"]:
            item["date"] = "2026-03-02"
        self.send("/repeats", moved)
        self.assertEqual({r["next"] for r in app.snapshot(self.db)["repeats"]}, {"2026-03-28"})

    def test_follows_a_renamed_customer_and_reports_an_old_rate(self):
        self.send("/repeats", self.begin)
        self.send("/contacts", dict(kind="customer", id=1, name="Cafe Uno"))
        self.send("/repeats", self.post((1, "2026-02-28", "102")))
        copy = next(d for d in app.snapshot(self.db)["documents"] if d["number"] == "102")
        self.assertEqual((copy["party"], copy["contact"]), ("Cafe Uno", 1))
        self.send("/tax-rates", dict(id=1, active=False))
        self.refused(self.post((1, "2026-03-28", "103")), "Cafe Uno: Choose a current sales tax rate")
        self.refused(self.begin, "turned off")

    def test_skip_and_stop(self):
        self.send("/repeats", self.begin)
        self.send("/repeats", dict(action="skip", id=1, next="2026-02-28"))
        self.refused(dict(action="skip", id=1, next="2026-02-28"), "Refresh")
        self.send("/repeats", dict(action="stop", id=1, next="2026-03-28"))
        self.assertEqual(app.snapshot(self.db)["repeats"], [])

    def test_bad_requests(self):
        soon = (date.today() + timedelta(days=5)).isoformat()
        for change, message in [(dict(every="day"), "how often"), (dict(every=[]), "how often"), (dict(next="2026-01-31"), "Start after"),
                                (dict(next="2026-02-30"), ""), (dict(last="2026-02-01"), "Start after"), (dict(terms=366), "terms"),
                                (dict(terms=True), "terms"), (dict(document=9), "void"), (dict(action="x"), "Unknown"), (dict(next="2200-01-01"), "Start after")]:
            with self.subTest(change=change):
                self.refused(dict(self.begin, **change), message)
        self.send("/repeats", dict(self.begin, next=soon))
        self.refused(self.post((1, soon, "102")), "isn't ready")
        self.refused(self.post(), "1–200")
        self.send("/documents", invoice(kind="bill", number="B", request_id="b", items=[dict(description="x", code="6000", quantity="1", price="1")]))
        self.send("/void", dict(document=1, date="2026-02-01", request_id="v"))
        self.refused(self.begin, "void")
        for body in ([], None, "x"):
            self.refused(body, "Unknown")

    def test_a_bill_repeats_with_its_own_numbers(self):
        def bill(party, number):
            self.send("/documents", dict(kind="bill", number=number, party=party, request_id=number, date="2026-01-31", due="2026-02-10",
                                         items=[dict(description="Rent", code="6000", quantity="1", price="900")]))
            return self.db.execute("SELECT max(id) FROM documents").fetchone()[0]
        rent = bill("Landlord", "JAN")
        bill("Other", "FEB")
        self.send("/repeats", dict(self.begin, document=rent))
        found = app.snapshot(self.db)["repeats"][0]
        self.assertEqual((found["kind"], found["party"], found["total"]), ("bill", "Landlord", "90000"))
        self.refused(self.post((1, found["next"], "jan")), "Bill number jan is already used")
        self.send("/repeats", self.post((1, found["next"], "FEB")))  # Another vendor's number doesn't matter.
        copy = app.snapshot(self.db)["documents"][-1]
        self.assertEqual((copy["kind"], copy["party"], copy["number"], copy["day"]), ("bill", "Landlord", "FEB", found["next"]))
        for _ in range(2):
            app.initialize(self.db)

    def test_schedules_from_before_bills_are_invoices(self):
        self.send("/repeats", self.begin)
        self.db.execute("ALTER TABLE repeats DROP COLUMN kind")
        app.initialize(self.db)
        self.assertEqual(app.snapshot(self.db)["repeats"][0]["kind"], "invoice")


class Access(OnlineTest):
    def test_accountants_cannot_use_repeating_invoices(self):
        reader, writer = self.member("reader@example.com", "accountant"), self.member("writer@example.com", "bookkeeper")
        self.assertEqual(writer.post(self.base + "/documents", **invoice())[0], 201)
        begin = dict(action="start", document=1, every="month", next="2026-02-28", terms=14)
        self.assertEqual(reader.post(self.base + "/repeats", **begin)[0], 403)
        self.assertEqual(writer.post(self.base + "/repeats", **begin)[0], 201)
        self.assertEqual(self.history()[0]["action"], "/repeats/start")


if __name__ == "__main__":
    unittest.main()
