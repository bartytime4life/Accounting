"""Estimates. They say what work would cost and don't touch the journal until one becomes an invoice."""
if __package__:
    from . import billing
else:
    import billing


def initialize(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS estimates(
            id INTEGER PRIMARY KEY AUTOINCREMENT, number TEXT UNIQUE NOT NULL COLLATE NOCASE,
            contact INTEGER NOT NULL REFERENCES contacts(id), party TEXT NOT NULL, day TEXT NOT NULL, expires TEXT,
            total INTEGER NOT NULL, tax INTEGER NOT NULL, tax_name TEXT, tax_rate INTEGER, rate_id INTEGER REFERENCES tax_rates(id),
            declined INTEGER NOT NULL DEFAULT 0, document INTEGER REFERENCES documents(id)
        );
        CREATE TABLE IF NOT EXISTS estimate_items(
            estimate INTEGER NOT NULL REFERENCES estimates(id), description TEXT NOT NULL,
            code TEXT NOT NULL REFERENCES accounts(code), quantity INTEGER NOT NULL, price INTEGER NOT NULL, taxable INTEGER NOT NULL
        );
    """)


def rows(db):
    estimates = {r["id"]: dict(r, total=str(r["total"]), tax=str(r["tax"]), items=[]) for r in db.execute(
        "SELECT * FROM estimates ORDER BY day DESC,id DESC")}
    for r in db.execute("SELECT * FROM estimate_items ORDER BY rowid"):
        estimates[r["estimate"]]["items"].append(dict(r, price=str(r["price"])))
    return list(estimates.values())


def find(db, key):
    row = db.execute("SELECT * FROM estimates WHERE id=?", (key,)).fetchone() if type(key) is int and 0 < key < 2**63 else None
    if not row:
        raise ValueError("Unknown estimate.")
    return row


def save(db, obj, field, amount):
    """Add an estimate, change one that isn't invoiced yet, or mark it declined or open again."""
    key = obj.get("id") if isinstance(obj, dict) else None
    if key is not None and find(db, key)["document"]:
        raise ValueError("This estimate already became an invoice.")
    if key is not None and "declined" in obj:
        db.execute("UPDATE estimates SET declined=? WHERE id=?", (obj["declined"] is True, key))
        return
    number, party, day = field(obj, "number", 40), field(obj, "party", 100), billing.iso(field(obj, "date", 10))
    expires = billing.iso(field(obj, "due", 10)) if obj.get("due") else None
    if expires and expires < day:
        raise ValueError("An estimate can't expire before its date.")
    if db.execute("SELECT 1 FROM estimates WHERE number=? AND id IS NOT ?", (number, key)).fetchone():
        raise ValueError(f"Estimate number {number} is already used.")
    items, _, total, contact, taxed, rate = billing.price(db, obj, field, amount, "invoice", party)
    values = (number, contact, party, day, expires, total, taxed, rate and rate["name"], rate and rate["rate"], rate and rate["id"])
    if key is None:
        key = db.execute("""INSERT INTO estimates(number,contact,party,day,expires,total,tax,tax_name,tax_rate,rate_id)
                            VALUES(?,?,?,?,?,?,?,?,?,?)""", values).lastrowid
    else:
        db.execute("""UPDATE estimates SET number=?,contact=?,party=?,day=?,expires=?,total=?,tax=?,tax_name=?,tax_rate=?,
                      rate_id=?,declined=0 WHERE id=?""", (*values, key))
        db.execute("DELETE FROM estimate_items WHERE estimate=?", (key,))
    db.executemany("INSERT INTO estimate_items(estimate,description,code,quantity,price,taxable,per) VALUES(?,?,?,?,?,?,?)", ((key, *item) for item in items))


def sheet(db, key):
    """One estimate with everything its PDF shows."""
    row = find(db, key)
    contact = db.execute("SELECT address,email FROM contacts WHERE id=?", (row["contact"],)).fetchone()
    items = [dict(r) for r in db.execute("SELECT description,quantity,price,per FROM estimate_items WHERE estimate=? ORDER BY rowid", (key,))]
    return dict(estimate=True, number=row["number"], party=row["party"], issued=row["day"], due=row["expires"], address=contact["address"],
                email=contact["email"], total=row["total"], tax=row["tax"], tax_name=row["tax_name"], tax_rate=row["tax_rate"],
                paid=0, credited=0, void=False, balance=row["total"], items=items)
