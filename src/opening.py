"""Opening balances for books that begin partway through a business's life.

Each unpaid invoice or bill gets its own entry so later payments can be tracked against it.
Those entries offset account 3900, and the main entry brings 3900 back to zero.
"""
from datetime import date

if __package__:
    from . import closed_books, contacts
    from .billing import CARRIED, iso
else:
    import closed_books
    import contacts
    from billing import CARRIED, iso

CLEARING = "3900"
LIMIT = 1000


def initialize(db):
    db.execute("CREATE TABLE IF NOT EXISTS opening_entries(entry INTEGER PRIMARY KEY REFERENCES journal(id))")


def status(db):
    row = db.execute("""SELECT min(j.day) day, count(*) entries FROM opening_entries o
                        JOIN journal j ON j.id=o.entry""").fetchone()
    return dict(row) if row["entries"] else None


def dollars(cents):
    return f"${abs(cents) // 100:,}.{abs(cents) % 100:02}"


def save(db, obj, field, amount, post):
    if isinstance(obj, dict) and obj.get("undo") is True:
        return undo(db)
    if status(db):
        raise ValueError("Opening balances are already entered. Undo them first to make a correction.")
    day, token = iso(field(obj, "date", 10)), field(obj, "request_id", 50)
    if day > date.today().isoformat():
        raise ValueError("The opening date cannot be in the future.")
    first = db.execute("SELECT min(day) FROM journal").fetchone()[0]
    if first and first <= day:
        raise ValueError(f"The books already have an entry on {first}. Choose an opening date before it.")
    kinds = dict(db.execute("SELECT code,kind FROM accounts"))
    rows, documents = obj.get("lines"), obj.get("documents")
    if not isinstance(rows, list) or not isinstance(documents, list) or len(documents) > LIMIT:
        raise ValueError(f"Include account balances and up to {LIMIT} unpaid invoices and bills.")

    lines = {}
    for row in rows:
        code = field(row, "code", 8)
        debit, credit = amount(row.get("debit")), amount(row.get("credit"))
        if code not in kinds or code in lines:
            raise ValueError("Use each existing account once.")
        if code in ("1100", "2000", CLEARING):
            raise ValueError("List unpaid invoices and bills instead of a receivables or payables balance.")
        if bool(debit) == bool(credit):
            raise ValueError(f"Account {code} needs one positive debit or credit.")
        lines[code] = debit - credit

    unpaid, net = [], 0
    for item in documents:
        kind, number, party = field(item, "kind", 8), field(item, "number", 40), field(item, "party", 100)
        if kind not in ("invoice", "bill"):
            raise ValueError("Choose an invoice or bill.")
        issued, due, value = iso(field(item, "issued", 10)), iso(field(item, "due", 10)), amount(item.get("amount"))
        if not value:
            raise ValueError(f"Enter the unpaid amount for {kind} {number}.")
        if not issued <= day or due < issued:
            raise ValueError(f"Check the dates for {kind} {number}. It must be issued by the opening date and due after that.")
        unpaid.append((kind, number, party, issued, due, value))
        net += value if kind == "invoice" else -value

    difference = sum(lines.values()) + net
    if difference:
        offset = obj.get("offset")
        if not isinstance(offset, str) or kinds.get(offset) != "Equity" or offset == CLEARING:
            more = "debits" if difference > 0 else "credits"
            raise ValueError(f"There are {dollars(difference)} more {more}. Correct the balances or choose an equity account for the difference.")
        lines[offset] = lines.get(offset, 0) - difference
    if unpaid and CLEARING not in kinds:
        db.execute("INSERT INTO accounts VALUES(?,'Opening balance clearing','Equity')", (CLEARING,))
    elif unpaid and kinds[CLEARING] != "Equity":
        raise ValueError("Account 3900 must be an equity account to bring in unpaid invoices and bills.")
    if net:
        lines[CLEARING] = net
    lines = {code: cents for code, cents in lines.items() if cents}
    if not lines and not unpaid:
        raise ValueError("Enter at least one balance.")

    entries = [post(db, day, "Opening balances", token, lines)] if lines else []
    for i, (kind, number, party, issued, due, value) in enumerate(unpaid):
        signed = value if kind == "invoice" else -value
        key = post(db, day, f"Opening balance · {kind.title()} {number} · {party}", f"{token}-{i}",
                   {"1100" if kind == "invoice" else "2000": signed, CLEARING: -signed})
        db.execute("INSERT INTO documents(id,kind,number,party,due,total,contact) VALUES(?,?,?,?,?,?,?)",
                   (key, kind, number, party, due, value, contacts.find(db, kind, party)))
        db.execute("INSERT INTO document_items(document,description,code,quantity,price) VALUES(?,?,?,1,?)",
                   (key, CARRIED + f"{issued}.", CLEARING, value))
        entries.append(key)
    db.executemany("INSERT INTO opening_entries VALUES(?)", ((e,) for e in entries))


def undo(db):
    """Remove opening balances that nothing depends on yet."""
    if not status(db):
        raise ValueError("There are no opening balances to undo.")
    closed_books.check(db, status(db)["day"])
    ours = "(SELECT entry FROM opening_entries)"
    if db.execute(f"SELECT 1 FROM payments WHERE document IN {ours} OR id IN {ours}").fetchone():
        raise ValueError("A payment is recorded against an opening invoice or bill, so these balances must stay. Use a journal entry to correct them.")
    if db.execute(f"""SELECT 1 FROM bank_matches WHERE entry IN {ours} UNION ALL
                      SELECT 1 FROM opening_items WHERE entry IN {ours}""").fetchone() or db.execute(
            f"""SELECT 1 FROM lines l JOIN journal j ON j.id=l.entry JOIN statements s ON s.code=l.code
                WHERE l.entry IN {ours} AND s.finished IS NOT NULL AND s.end>=j.day""").fetchone():
        raise ValueError("A bank reconciliation uses these balances. Reopen it and undo its matches first.")
    if db.execute(f"SELECT 1 FROM credits WHERE document IN {ours}").fetchone():
        raise ValueError("A credit is recorded against an opening invoice or bill, so these balances must stay.")
    if db.execute(f"SELECT 1 FROM receipts WHERE document IN {ours}").fetchone():
        raise ValueError("A file is attached to an opening invoice or bill. Remove it first.")
    entries = [r[0] for r in db.execute("SELECT entry FROM opening_entries")]
    db.execute("DELETE FROM opening_entries")
    for table, column in (("document_items", "document"), ("documents", "id"), ("lines", "entry"), ("journal", "id")):
        db.executemany(f"DELETE FROM {table} WHERE {column}=?", ((e,) for e in entries))
