"""Repeating invoices. A schedule says what to bill and when. A person posts each invoice once it's ready."""
from calendar import monthrange
from datetime import date, timedelta

if __package__:
    from . import billing, quantities, tax
else:
    import billing
    import quantities
    import tax

# Months or days between invoices. The browser has the same list.
EVERY = {"week": (0, 7), "2 weeks": (0, 14), "month": (1, 0), "quarter": (3, 0), "year": (12, 0)}


def initialize(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS repeats(
            id INTEGER PRIMARY KEY AUTOINCREMENT, contact INTEGER NOT NULL REFERENCES contacts(id),
            every TEXT NOT NULL, day INTEGER NOT NULL, next TEXT NOT NULL, last TEXT,
            terms INTEGER NOT NULL, tax_rate INTEGER REFERENCES tax_rates(id)
        );
        CREATE TABLE IF NOT EXISTS repeat_items(
            repeat INTEGER NOT NULL REFERENCES repeats(id) ON DELETE CASCADE, description TEXT NOT NULL,
            code TEXT NOT NULL REFERENCES accounts(code), quantity INTEGER NOT NULL,
            price INTEGER NOT NULL, taxable INTEGER NOT NULL
        );
    """)


def after(current, every, day):
    """The date following this one. A schedule for the 31st uses the last day of shorter months."""
    current, (months, days) = date.fromisoformat(current), EVERY[every]
    if days:
        return (current + timedelta(days=days)).isoformat()
    year, month = divmod(current.year * 12 + current.month - 1 + months, 12)
    return date(year, month + 1, min(day, monthrange(year, month + 1)[1])).isoformat()


def rows(db):
    repeats = {r["id"]: dict(r, items=[]) for r in db.execute(
        """SELECT r.*, c.name party, t.rate FROM repeats r JOIN contacts c ON c.id=r.contact
           LEFT JOIN tax_rates t ON t.id=r.tax_rate ORDER BY r.next,c.name,r.id""")}
    for r in db.execute("SELECT * FROM repeat_items ORDER BY rowid"):
        repeats[r["repeat"]]["items"].append(dict(r))
    result = []
    for r in repeats.values():
        total = sum(quantities.amount(i) for i in r["items"])
        taxed = tax.amount(sum(quantities.amount(i) for i in r["items"] if i["taxable"]), r["rate"]) if r["rate"] else 0
        result.append(dict(id=r["id"], contact=r["contact"], party=r["party"], every=r["every"], next=r["next"],
                           last=r["last"], terms=r["terms"], description=r["items"][0]["description"], total=str(total + taxed)))
    return result


def save(db, obj, field, amount, post):
    action = obj.get("action") if isinstance(obj, dict) else None
    if action == "start":
        return start(db, obj, field)
    if action == "post":
        return post_ready(db, obj, field, amount, post)
    if action not in ("skip", "stop"):
        raise ValueError("Unknown action.")
    repeat = find(db, obj, field)
    if action == "skip":
        advance(db, repeat)
    else:
        db.execute("DELETE FROM repeats WHERE id=?", (repeat["id"],))


def find(db, obj, field):
    """The schedule, if it is still waiting on the date the person saw."""
    key = obj.get("id") if isinstance(obj, dict) else None
    repeat = db.execute("""SELECT r.*, c.name party FROM repeats r JOIN contacts c ON c.id=r.contact WHERE r.id=?""",
                        (key,)).fetchone() if type(key) is int and 0 < key < 2**63 else None
    if not repeat or repeat["next"] != field(obj, "next", 10):
        raise ValueError("This repeating invoice has changed or was already posted. Refresh and check.")
    return repeat


def advance(db, repeat):
    following = after(repeat["next"], repeat["every"], repeat["day"])
    if repeat["last"] and following > repeat["last"]:
        db.execute("DELETE FROM repeats WHERE id=?", (repeat["id"],))
    else:
        db.execute("UPDATE repeats SET next=? WHERE id=?", (following, repeat["id"]))


def start(db, obj, field):
    """Repeat an invoice that was already posted."""
    key, every, terms = obj.get("document"), obj.get("every"), obj.get("terms")
    doc = db.execute("SELECT d.*, j.day FROM documents d JOIN journal j ON j.id=d.id WHERE d.id=? AND d.kind='invoice'",
                     (key,)).fetchone() if type(key) is int and 0 < key < 2**63 else None
    if not doc or doc["void_entry"]:
        raise ValueError("Choose an invoice that isn't void.")
    if db.execute("SELECT 1 FROM opening_entries WHERE entry=?", (key,)).fetchone():
        raise ValueError("This invoice came from opening balances. Post a new one and repeat that.")
    if not isinstance(every, str) or every not in EVERY:
        raise ValueError("Choose how often to repeat.")
    if type(terms) is not int or not 0 <= terms <= 365:
        raise ValueError("Use payment terms of 0 to 365 days.")
    first = billing.iso(field(obj, "next", 10))
    last = billing.iso(field(obj, "last", 10)) if obj.get("last") else None
    if not doc["day"] < first < "2100" or (last and not first <= last < "2100"):
        raise ValueError("Start after this invoice's date, and end on or after the start.")
    rate = None
    if doc["tax_rate"]:
        rate = db.execute("SELECT id FROM tax_rates WHERE active AND name=? AND rate=?", (doc["tax_name"], doc["tax_rate"])).fetchone()
        if not rate:
            raise ValueError("This invoice's sales tax rate is turned off. Post a new one with a current rate and repeat that.")
    repeat = db.execute("INSERT INTO repeats(contact,every,day,next,last,terms,tax_rate) VALUES(?,?,?,?,?,?,?)",
                        (doc["contact"], every, int(first[8:]), first, last, terms, rate and rate["id"])).lastrowid
    db.execute("""INSERT INTO repeat_items(repeat,description,code,quantity,price,taxable,per) SELECT ?,description,code,quantity,price,taxable,per
                  FROM document_items WHERE document=? ORDER BY rowid""", (repeat, key))


def post_ready(db, obj, field, amount, post):
    """Post the chosen invoices together. If one can't be posted, none are."""
    chosen, token = obj.get("invoices"), field(obj, "request_id", 50)
    if not isinstance(chosen, list) or not 1 <= len(chosen) <= 200:
        raise ValueError("Choose 1–200 invoices to post.")
    # A day of room, because the browser may be in a later time zone than the server.
    limit = (date.today() + timedelta(days=1)).isoformat()
    for i, item in enumerate(chosen):
        repeat = find(db, item, field)
        try:
            day, number = billing.iso(field(item, "date", 10)), field(item, "number", 40)
            if repeat["next"] > limit or day > limit:
                raise ValueError("This invoice isn't ready to post yet.")
            if db.execute("SELECT 1 FROM documents WHERE kind='invoice' AND number=?", (number,)).fetchone():
                raise ValueError(f"Invoice number {number} is already used.")
            items = [dict(description=r["description"], code=r["code"], quantity=quantities.show(r),
                          price=f"{r['price'] // 100}.{r['price'] % 100:02d}", taxable=bool(r["taxable"]))
                     for r in db.execute("SELECT * FROM repeat_items WHERE repeat=? ORDER BY rowid", (repeat["id"],))]
            billing.save(db, "/documents", dict(
                kind="invoice", number=number, party=repeat["party"], date=day, items=items, tax_rate=repeat["tax_rate"],
                due=(date.fromisoformat(day) + timedelta(days=repeat["terms"])).isoformat(), request_id=f"{token}-{i}"),
                field, amount, post)
        except ValueError as error:
            raise ValueError(f"{repeat['party']}: {error}") from error
        advance(db, repeat)
