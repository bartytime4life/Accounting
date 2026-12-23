from zipfile import ZipFile

from src import app, exporting
from tests.test_sorting import Books

YEAR = dict(code="5000", start="2026-01-01", end="2026-12-31", amount="12000")


class Budgets(Books):
    def rows(self):
        return app.snapshot(self.db)["budgets"]

    def test_add_change_and_remove(self):
        self.send("/budgets", YEAR)
        row, = self.rows()
        self.assertEqual(row, dict(id=1, code="5000", start="2026-01-01", end="2026-12-31", cents="1200000", shared=0))
        self.send("/budgets", dict(YEAR, id=1, amount="99.5", shared=True))
        self.assertEqual([(r["cents"], r["shared"]) for r in self.rows()], [("9950", 1)])
        self.send("/budgets", dict(YEAR, start="2026-07-01"))
        self.assertIn("already has a budget", self.send("/budgets", YEAR, 400))
        self.assertIn("already has a budget", self.send("/budgets", dict(YEAR, id=2), 400))
        with exporting.books(self.db) as file, ZipFile(file) as archive:
            self.assertIn("5000", archive.read("budgets.csv").decode("utf-8-sig"))
            self.assertNotIn("other/budgets.csv", archive.namelist())
        self.send("/budgets", dict(id=1, remove=True))
        self.assertEqual([r["id"] for r in self.rows()], [2])
        self.assertIn("no longer exists", self.send("/budgets", dict(id=1, remove=True), 400))

    def test_refuses_what_makes_no_sense(self):
        for change, message in ((dict(code="1000"), "expense account"), (dict(code="1100"), "expense account"), (dict(code="4000"), "expense account"),
                                (dict(code="9999"), "expense account"), (dict(end="2025-12-31"), "on or after"), (dict(amount="0"), "above zero"),
                                (dict(amount="-5"), "positive"), (dict(start="soon"), "Invalid isoformat"), (dict(id=True), "no longer"), (dict(id="1"), "no longer")):
            self.assertIn(message, self.send("/budgets", dict(YEAR, **change), 400))
        self.assertEqual(self.rows(), [])
