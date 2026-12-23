"""Undo a mistaken payment or journal entry with a second entry that cancels it. Both stay in the journal."""
from datetime import date

if __package__:
    from .billing import PAID, iso
else:
    from billing import PAID, iso


def initialize(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS reversals(
            id INTEGER PRIMARY KEY REFERENCES journal(id), entry INTEGER NOT NULL UNIQUE REFERENCES journal(id)
        );
        -- What a reversed payment covered. Its rows leave payments, so every balance is right without knowing about this.
        CREATE TABLE IF NOT EXISTS undone_payments(
            id INTEGER NOT NULL REFERENCES journal(id), document INTEGER NOT NULL REFERENCES documents(id),
            code TEXT NOT NULL REFERENCES accounts(code), cents INTEGER NOT NULL, reference TEXT, PRIMARY KEY(id,document)
        );
    """)


def rows(db):
    return [dict(r) for r in db.execute("SELECT id,entry FROM reversals ORDER BY id")]


def undone(db):
    return [dict(r, cents=str(r["cents"])) for r in db.execute("""SELECT p.*, j.day, r.id reversal FROM undone_payments p
        JOIN journal j ON j.id=p.id JOIN reversals r ON r.entry=p.id ORDER BY j.day,p.id,p.document""")]


def save(db, obj, field, post):
    key = obj.get("entry") if isinstance(obj, dict) else None
    entry = db.execute("SELECT id,day,memo FROM journal WHERE id=?", (key,)).fetchone() if type(key) is int and 0 < key < 2**63 else None
    if not entry:
        raise ValueError("Unknown journal entry.")

    def found(query):
        return db.execute(query, dict(key=key)).fetchone()

    if found("SELECT 1 FROM reversals WHERE :key IN (id,entry)"):
        raise ValueError("This entry was already reversed, or reverses another one.")
    if found("SELECT 1 FROM documents WHERE :key IN (id,void_entry) UNION SELECT 1 FROM credits WHERE :key IN (id,refund_entry)"):
        raise ValueError("This belongs to an invoice or bill. Open that to void or credit it.")
    if found("SELECT 1 FROM opening_entries WHERE entry=:key"):
        raise ValueError("This came from opening balances. Undo those to correct it.")
    if found("SELECT 1 FROM bank_matches WHERE entry=:key UNION SELECT 1 FROM opening_items WHERE entry=:key"):
        raise ValueError("This is matched to your bank statement. If it's still wrong, undo the match in Reconcile first.")
    day = iso(field(obj, "date", 10))
    if day < entry["day"] or day > max(entry["day"], date.today().isoformat()):
        raise ValueError("Reverse it on or after its own date and no later than today.")
    short = found(f"""SELECT d.kind, d.number FROM payments p JOIN documents d ON d.id=p.document
                      WHERE p.id=:key AND {PAID}-p.cents<0""")
    if short:
        raise ValueError(f"Part of this payment was refunded on {short['kind']} {short['number']}, so it can't be reversed.")
    lines = {r["code"]: -r["cents"] for r in db.execute("SELECT code,cents FROM lines WHERE entry=?", (key,))}
    back = post(db, day, f"Reversal of #{key} · {entry['memo']}"[:200], field(obj, "request_id", 64), lines)
    db.execute("INSERT INTO reversals VALUES(?,?)", (back, key))
    db.execute("INSERT INTO undone_payments SELECT id,document,code,cents,reference FROM payments WHERE id=?", (key,))
    db.execute("DELETE FROM payments WHERE id=?", (key,))
