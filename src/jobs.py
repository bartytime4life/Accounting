"""Jobs, to see what each piece of work earned. A job is a label on an entry, so it never changes the accounts.

Voids, credits and reversals follow the entry they correct, which the browser works out.
"""
import sqlite3


def initialize(db):
    """Runs inside the caller's transaction."""
    db.execute("""CREATE TABLE IF NOT EXISTS jobs(id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE COLLATE NOCASE,
        contact INTEGER REFERENCES contacts(id), active INTEGER NOT NULL DEFAULT 1)""")
    db.execute("""CREATE TABLE IF NOT EXISTS entry_jobs(entry INTEGER PRIMARY KEY REFERENCES journal(id),
        job INTEGER NOT NULL REFERENCES jobs(id))""")
    if "job" not in {r["name"] for r in db.execute("PRAGMA table_info(repeats)")}:
        db.execute("ALTER TABLE repeats ADD COLUMN job INTEGER REFERENCES jobs(id)")


def rows(db):
    return [dict(r) for r in db.execute("SELECT * FROM jobs ORDER BY active DESC,name,id")]


def assigned(db):
    return [dict(r) for r in db.execute("SELECT entry,job FROM entry_jobs ORDER BY entry")]


def whole(value):
    return type(value) is int and 0 < value < 2**63


def put(db, entry, job):
    if not whole(job) or not db.execute("SELECT 1 FROM jobs WHERE id=?", (job,)).fetchone():
        raise ValueError("Choose a job on the list.")
    db.execute("INSERT INTO entry_jobs VALUES(?,?) ON CONFLICT(entry) DO UPDATE SET job=excluded.job", (entry, job))


def save(db, obj, field):
    """Add or change a job, or put entries on one. A job of null takes them off."""
    if isinstance(obj, dict) and "entries" in obj:
        entries, job = obj["entries"], obj.get("job")
        if not isinstance(entries, list) or not 1 <= len(entries) <= 500 or not all(map(whole, entries)):
            raise ValueError("Choose 1–500 entries.")
        for entry in entries:
            if job is None:
                db.execute("DELETE FROM entry_jobs WHERE entry=?", (entry,))
                continue
            if not db.execute("""SELECT 1 FROM lines l JOIN accounts a ON a.code=l.code
                                 WHERE l.entry=? AND a.kind IN ('Revenue','Expense')""", (entry,)).fetchone():
                raise ValueError(f"Entry #{entry} has no income or cost to put on a job.")
            if db.execute("""SELECT 1 FROM documents WHERE void_entry=?1 UNION SELECT 1 FROM credits WHERE id=?1
                             UNION SELECT 1 FROM reversals WHERE id=?1""", (entry,)).fetchone():
                raise ValueError(f"Entry #{entry} follows the one it corrects. Change that instead.")
            put(db, entry, job)
        return
    name = " ".join(field(obj, "name", 100).split())
    key, contact, active = obj.get("id"), obj.get("contact"), obj.get("active") is not False
    if contact is not None and (not whole(contact) or not db.execute(
            "SELECT 1 FROM contacts WHERE id=? AND kind='customer'", (contact,)).fetchone()):
        raise ValueError("Choose a saved customer, or leave it blank.")
    try:
        if key is None:
            db.execute("INSERT INTO jobs(name,contact,active) VALUES(?,?,?)", (name, contact, active))
        elif not whole(key) or not db.execute("UPDATE jobs SET name=?,contact=?,active=? WHERE id=?", (name, contact, active, key)).rowcount:
            raise ValueError("That job no longer exists.")
    except sqlite3.IntegrityError:
        raise ValueError("A job with that name already exists.") from None
