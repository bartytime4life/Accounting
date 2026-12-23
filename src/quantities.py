"""Quantities on invoices, bills and estimates, such as 3 or 1.25 hours.

Each is stored as two whole numbers, quantity and per: 1.25 is 125 per 100. Amounts are cents, with half a cent
rounded up. The browser works them out the same way in tax.js.
"""
import re

# The amount of an item, in a query on a table with quantity, price and per.
AMOUNT = "((2*quantity*price+per)/(2*per))"
NUMBER = "CASE per WHEN 1 THEN quantity ELSE quantity*1.0/per END"


def initialize(db):
    for table in ("document_items", "estimate_items", "repeat_items"):
        if "per" not in {r["name"] for r in db.execute(f"PRAGMA table_info({table})")}:
            db.execute(f"ALTER TABLE {table} ADD COLUMN per INTEGER NOT NULL DEFAULT 1")


def read(text):
    """Typed text as quantity and per, with no more decimals than it needs."""
    whole, _, part = text.partition(".")
    part = part.rstrip("0")
    if not re.fullmatch(r"[0-9]{1,6}(\.[0-9]{1,2})?", text) or not int(whole + part):
        raise ValueError("Enter a positive quantity with up to two decimal places.")
    return int(whole + part), 10 ** len(part)


def amount(item):
    return (2 * item["quantity"] * item["price"] + item["per"]) // (2 * item["per"])


def show(item, group=""):
    whole, part = divmod(item["quantity"], item["per"])
    return f"{whole:{group}}" + (f".{part:0{len(str(item['per'])) - 1}}" if item["per"] > 1 else "")
