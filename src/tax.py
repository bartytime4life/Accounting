"""Sales tax rates and calculation. Rates are stored as ten-thousandths of one percent."""
import re

SCALE = 1_000_000
ACCOUNT = "2200"


def initialize(db):
    db.execute("""CREATE TABLE IF NOT EXISTS tax_rates(
        id INTEGER PRIMARY KEY, name TEXT NOT NULL COLLATE NOCASE, rate INTEGER NOT NULL CHECK(rate>0),
        active INTEGER NOT NULL DEFAULT 1)""")
    columns = {r["name"] for r in db.execute("PRAGMA table_info(documents)")}
    for column, kind in (("tax", "INTEGER NOT NULL DEFAULT 0"), ("tax_name", "TEXT"), ("tax_rate", "INTEGER"),
                         ("void_entry", "INTEGER REFERENCES journal(id)")):
        if column not in columns:
            db.execute(f"ALTER TABLE documents ADD COLUMN {column} {kind}")
    if "taxable" not in {r["name"] for r in db.execute("PRAGMA table_info(document_items)")}:
        db.execute("ALTER TABLE document_items ADD COLUMN taxable INTEGER NOT NULL DEFAULT 0")


def rows(db):
    return [dict(r) for r in db.execute("SELECT * FROM tax_rates ORDER BY active DESC,name,id")]


def save(db, obj, field):
    """Add a rate, or turn one on or off. A changed rate is a new rate, so past invoices stay clear."""
    if isinstance(obj, dict) and obj.get("id") is not None:
        key = obj["id"]
        if type(key) is not int or not 0 < key < 2**63 or not db.execute(
                "UPDATE tax_rates SET active=? WHERE id=?", (obj.get("active") is True, key)).rowcount:
            raise ValueError("That tax rate no longer exists.")
        return
    name, raw = field(obj, "name", 60), field(obj, "percent", 8)
    if not re.fullmatch(r"[0-9]{1,2}(\.[0-9]{1,4})?", raw):
        raise ValueError("Enter a percentage below 100 with up to four decimal places, such as 8.25.")
    whole, _, part = raw.partition(".")
    rate = int(whole) * 10000 + int(part.ljust(4, "0"))
    if not rate:
        raise ValueError("Leave tax off instead of adding a 0% rate.")
    if db.execute("SELECT 1 FROM tax_rates WHERE active AND name=?", (name,)).fetchone():
        raise ValueError("Turn off the current rate with that name first.")
    db.execute("INSERT INTO tax_rates(name,rate) VALUES(?,?)", (name, rate))


def amount(base, rate):
    """Tax in cents, with half a cent rounded up."""
    return (base * rate + SCALE // 2) // SCALE


def account(db):
    row = db.execute("SELECT kind FROM accounts WHERE code=?", (ACCOUNT,)).fetchone()
    if not row:
        # Older books may already use the name on another code.
        taken = db.execute("SELECT 1 FROM accounts WHERE name='Sales tax payable'").fetchone()
        db.execute("INSERT INTO accounts VALUES(?,?,'Liability')",
                   (ACCOUNT, "Sales tax payable (invoices)" if taken else "Sales tax payable"))
        db.execute("INSERT OR IGNORE INTO flow_roles VALUES(?,'Operating')", (ACCOUNT,))
    elif row["kind"] != "Liability":
        raise ValueError("Account 2200 must be a liability to record sales tax.")
    return ACCOUNT
