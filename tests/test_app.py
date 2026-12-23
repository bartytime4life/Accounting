import sqlite3
import unittest
from tempfile import TemporaryDirectory
from pathlib import Path

from src.app import connect, initialize, save, snapshot


def entry(*rows):
    return dict(date="2026-01-01", description="Test", request_id="one",
                lines=[dict(code=k, debit=d, credit=c) for k, d, c in rows])


class Books(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "test.sqlite3"
        self.db = connect(self.path)
        self.addCleanup(self.db.close)
        initialize(self.db)
        self.split = entry(("1000", "0.10", ""), ("1010", "0.20", ""), ("4000", "", "0.30"))

    def test_split_persists(self):
        save(self.db, "/entries", self.split)
        self.db.close()
        db = connect(self.path)
        self.addCleanup(db.close)
        initialize(db)
        state = snapshot(db)
        self.assertEqual(len(state["entries"]), 1)
        self.assertEqual({a["code"]: a["balance"] for a in state["accounts"] if int(a["balance"])},
                         {"1000": "10", "1010": "20", "4000": "-30"})

    def test_reject_invalid_lines(self):
        for row in [("1000", "2", ""), ("1000", "1.001", ""), ("1000", "-1", ""),
                    ("1000", "", ""), ("1000", "2", "1"), ("4000", "1", "")]:
            with self.subTest(row=row), self.assertRaises(ValueError):
                save(self.db, "/entries", entry(row, ("4000", "", "1")))
        self.assertFalse(snapshot(self.db)["entries"])

    def test_mistyped_years_are_refused(self):
        for day in ("0206-07-01", "1969-12-31", "2100-01-01"):
            with self.subTest(day=day), self.assertRaisesRegex(ValueError, "year"):
                save(self.db, "/entries", dict(self.split, date=day))
        self.assertFalse(snapshot(self.db)["entries"])
        save(self.db, "/entries", dict(self.split, date="1970-01-01"))

    def test_atomic_failure(self):
        self.split["lines"][-1]["code"] = "9999"
        with self.assertRaises(sqlite3.IntegrityError):
            save(self.db, "/entries", self.split)
        self.assertFalse(snapshot(self.db)["entries"])
        self.assertFalse(self.db.execute("SELECT * FROM lines").fetchall())

    def test_repeat_submission(self):
        save(self.db, "/entries", self.split)
        with self.assertRaises(sqlite3.IntegrityError):
            save(self.db, "/entries", self.split)
        self.assertEqual(len(snapshot(self.db)["entries"]), 1)

    def test_accounts(self):
        account = dict(code="1234", name="Savings", kind="Asset")
        save(self.db, "/accounts", account)
        with self.assertRaises(sqlite3.IntegrityError):
            save(self.db, "/accounts", dict(account, code="1235", name="savings"))
        with self.assertRaises(ValueError):
            save(self.db, "/accounts", dict(account, kind="Unknown"))
        self.assertIn("1234", [a["code"] for a in snapshot(self.db)["accounts"]])
