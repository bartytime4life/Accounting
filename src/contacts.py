"""Saved customers and vendors. Documents link here but keep the name they were issued with."""
import sqlite3

KINDS = {"invoice": "customer", "bill": "vendor"}


def initialize(db):
    """Create the table, and link documents from before contacts existed."""
    db.execute("""CREATE TABLE IF NOT EXISTS contacts(
        id INTEGER PRIMARY KEY, kind TEXT NOT NULL CHECK(kind IN ('customer','vendor')),
        name TEXT NOT NULL COLLATE NOCASE, email TEXT NOT NULL DEFAULT '', phone TEXT NOT NULL DEFAULT '',
        address TEXT NOT NULL DEFAULT '', terms INTEGER, exempt INTEGER NOT NULL DEFAULT 0,
        active INTEGER NOT NULL DEFAULT 1, UNIQUE(kind,name))""")
    if "contractor" not in {r["name"] for r in db.execute("PRAGMA table_info(contacts)")}:
        db.execute("ALTER TABLE contacts ADD COLUMN contractor INTEGER NOT NULL DEFAULT 0")
    if "contact" in {r["name"] for r in db.execute("PRAGMA table_info(documents)")}:
        return
    db.execute("ALTER TABLE documents ADD COLUMN contact INTEGER REFERENCES contacts(id)")
    for r in list(db.execute("SELECT id,kind,party FROM documents ORDER BY id")):
        db.execute("UPDATE documents SET contact=? WHERE id=?", (find(db, r["kind"], r["party"]), r["id"]))
    # Numbers are unique per vendor, even after the vendor is renamed.
    db.execute("DROP INDEX IF EXISTS vendor_no")
    db.execute("CREATE UNIQUE INDEX vendor_no ON documents(contact,number) WHERE kind='bill'")


def find(db, document, name):
    """The contact with this name, saved on first use."""
    kind = KINDS[document]
    row = db.execute("SELECT id FROM contacts WHERE kind=? AND name=?", (kind, name)).fetchone()
    return row["id"] if row else db.execute("INSERT INTO contacts(kind,name) VALUES(?,?)", (kind, name)).lastrowid


def optional(obj, key, limit):
    value = obj.get(key, "")
    if not isinstance(value, str) or len(value.strip()) > limit:
        raise ValueError(f"Use up to {limit} characters for {key}.")
    return value.strip()


def save(db, obj, field):
    name = " ".join(field(obj, "name", 100).split())
    email, phone, address = optional(obj, "email", 254), optional(obj, "phone", 40), optional(obj, "address", 300)
    if email and "@" not in email:
        raise ValueError("Enter a valid email address.")
    terms = obj.get("terms")
    if terms is not None and (type(terms) is not int or not 0 <= terms <= 365):
        raise ValueError("Use payment terms of 0 to 365 days.")
    kind, key = obj.get("kind"), obj.get("id")
    if kind not in KINDS.values():
        raise ValueError("Choose a customer or vendor.")
    contractor = obj.get("contractor") is True and kind == "vendor"
    exempt, active = obj.get("exempt") is True and kind == "customer", obj.get("active") is not False
    try:
        if key is None:
            db.execute("INSERT INTO contacts(kind,name,email,phone,address,terms,exempt,active,contractor) VALUES(?,?,?,?,?,?,?,?,?)",
                       (kind, name, email, phone, address, terms, exempt, active, contractor))
        elif type(key) is not int or not 0 < key < 2**63 or not db.execute(
                """UPDATE contacts SET name=?,email=?,phone=?,address=?,terms=?,exempt=?,active=?,contractor=?
                   WHERE id=? AND kind=?""", (name, email, phone, address, terms, exempt, active, contractor, key, kind)).rowcount:
            raise ValueError(f"That {kind} no longer exists.")
    except sqlite3.IntegrityError:
        raise ValueError(f"A {kind} with that name already exists.") from None


def rows(db):
    return [dict(r) for r in db.execute("SELECT * FROM contacts ORDER BY name,id")]
