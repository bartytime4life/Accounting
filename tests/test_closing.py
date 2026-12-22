import unittest
from datetime import date, timedelta

from src import app, starters
from tests.test_online import OnlineTest


def entry(day, token):
    return dict(date=day, description="Rent", request_id=token, lines=[dict(code="6000", debit="5", credit=""), dict(code="1000", debit="", credit="5")])


def bill(day, number="1"):
    return dict(kind="bill", number=number, party="Paper Co", date=day, due="2026-12-31", request_id="d" + number,
                items=[dict(description="Paper", code="6000", quantity="1", price="20")])


class Closing(unittest.TestCase):
    def setUp(self):
        self.db = app.connect(":memory:")
        self.addCleanup(self.db.close)
        app.initialize(self.db, *starters.build("sole", "services"))

    def send(self, path, body, status=201):
        reply = app.act(self.db, path, body)
        self.assertEqual(reply[1], status, reply[0])
        return reply[0]

    def refused(self, path, body):
        before = list(self.db.iterdump())
        self.assertIn("closed through 2026-01-31", self.send(path, body, 400))
        self.assertEqual(list(self.db.iterdump()), before)

    def test_nothing_in_a_closed_period_can_change(self):
        self.send("/opening", dict(date="2025-12-31", offset="3000", lines=[dict(code="1000", debit="900", credit="")], documents=[], request_id="o"))
        self.send("/documents", bill("2026-01-10"))
        key = app.snapshot(self.db)["documents"][0]["id"]
        self.send("/close", dict(through="2026-01-31"))
        self.assertEqual(app.snapshot(self.db)["closed"], "2026-01-31")
        self.refused("/entries", entry("2026-01-31", "a"))
        self.refused("/documents", bill("2026-01-31", "2"))
        self.refused("/payments", dict(document=key, code="1000", date="2026-01-31", amount="5", request_id="p"))
        self.refused("/void", dict(document=key, date="2026-01-31", request_id="v"))
        self.refused("/opening", dict(undo=True))
        # The day after is open, including for something billed in the closed period.
        self.send("/entries", entry("2026-02-01", "b"))
        self.send("/payments", dict(document=key, code="1000", date="2026-02-01", amount="5", request_id="p"))

    def test_opening_balances_cannot_go_into_a_closed_period(self):
        self.send("/close", dict(through="2026-01-31"))
        self.refused("/opening", dict(date="2025-12-31", offset="3000", lines=[dict(code="1000", debit="9", credit="")], documents=[], request_id="o"))

    def test_reopening(self):
        self.send("/close", dict(through="2026-01-31"))
        self.send("/close", dict(through="2025-12-31"))
        self.send("/entries", entry("2026-01-31", "a"))
        self.send("/close", dict(through=None))
        self.assertIsNone(app.snapshot(self.db)["closed"])
        self.send("/entries", entry("2025-12-31", "b"))

    def test_only_a_past_date_closes(self):
        for body in ({}, [], dict(through=""), dict(through="soon"), dict(through="20260131"), dict(through=5), dict(through=True),
                     dict(through=(date.today() + timedelta(days=2)).isoformat())):
            with self.subTest(body):
                self.send("/close", body, 400)
        self.assertIsNone(app.snapshot(self.db)["closed"])


class Access(OnlineTest):
    def test_only_owners_close_and_history_shows_it(self):
        for role in ("bookkeeper", "accountant"):
            browser = self.member(role + "@example.com", role)
            self.assertEqual(browser.post(self.base + "/close", through="2026-01-31")[0], 403)
        self.assertEqual(self.owner.post(self.base + "/close", through="2026-01-31"), (201, True))
        self.assertEqual(browser.get(self.base + "/books")[1]["closed"], "2026-01-31")
        self.assertEqual(self.owner.post(self.base + "/close", through=None), (201, True))
        actions = [h["action"] for h in self.history()]
        self.assertTrue({"/close", "/close/reopen"} <= set(actions), actions)


if __name__ == "__main__":
    unittest.main()
