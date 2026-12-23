"""Budgets: how much may go to one account in one period. What was spent comes from the journal, so nothing here changes the books.

One marked as shared is published for Production Demand Desk and the other apps. See publishing.py.
"""
import sqlite3
from secrets import token_hex

if __package__:
    from .billing import accounts_and_cash, iso
else:
    from billing import accounts_and_cash, iso


def initialize(db):
    """Runs inside the caller's transaction."""
    # key names the budget outside these books, where a restore can use an id again.
    db.execute("""CREATE TABLE IF NOT EXISTS budgets(id INTEGER PRIMARY KEY, code TEXT NOT NULL REFERENCES accounts(code),
        start TEXT NOT NULL, end TEXT NOT NULL, cents INTEGER NOT NULL CHECK(cents > 0), shared INTEGER NOT NULL DEFAULT 0,
        key TEXT NOT NULL UNIQUE, UNIQUE(code,start,end))""")


def rows(db):
    return [dict(id=r["id"], code=r["code"], start=r["start"], end=r["end"], cents=str(r["cents"]), shared=r["shared"])
            for r in db.execute("SELECT * FROM budgets ORDER BY end DESC,start DESC,CAST(code AS INTEGER),code")]


def save(db, obj, field, amount):
    """Add, change or remove a budget."""
    key = obj.get("id") if isinstance(obj, dict) else None
    if key is not None and (type(key) is not int or not 0 < key < 2**63 or not db.execute("SELECT 1 FROM budgets WHERE id=?", (key,)).fetchone()):
        raise ValueError("That budget no longer exists.")
    if key is not None and obj.get("remove") is True:
        db.execute("DELETE FROM budgets WHERE id=?", (key,))
        return
    code, start, end = field(obj, "code", 8), iso(field(obj, "start", 10)), iso(field(obj, "end", 10))
    accounts, cash = accounts_and_cash(db)
    if code not in accounts or accounts[code]["kind"] not in ("Asset", "Expense") or code in cash or code == "1100":
        raise ValueError("Choose an expense account, or an asset you buy such as inventory or equipment.")
    if start > end:
        raise ValueError("End on or after the start.")
    cents = amount(field(obj, "amount", 13))
    if not cents:
        raise ValueError("Enter an amount above zero.")
    values = code, start, end, cents, obj.get("shared") is True
    try:
        if key is None:
            db.execute("INSERT INTO budgets(code,start,end,cents,shared,key) VALUES(?,?,?,?,?,?)", (*values, token_hex(12)))
        else:
            db.execute("UPDATE budgets SET code=?,start=?,end=?,cents=?,shared=? WHERE id=?", (*values, key))
    except sqlite3.IntegrityError:
        raise ValueError("This account already has a budget for these dates. Change that one instead.") from None
