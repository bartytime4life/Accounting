"""Invoice and bill subledgers. Each document and payment references a journal entry."""
import re
from datetime import date


def initialize(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS documents(
            id INTEGER PRIMARY KEY REFERENCES journal(id),
            kind TEXT NOT NULL CHECK(kind IN ('invoice','bill')),
            number TEXT NOT NULL COLLATE NOCASE, party TEXT NOT NULL COLLATE NOCASE,
            due TEXT NOT NULL, total INTEGER NOT NULL CHECK(total>0)
        );
        CREATE UNIQUE INDEX IF NOT EXISTS invoice_no ON documents(number) WHERE kind='invoice';
        CREATE TABLE IF NOT EXISTS contacts(
            id INTEGER PRIMARY KEY, kind TEXT NOT NULL CHECK(kind IN ('invoice','bill')),
            name TEXT NOT NULL COLLATE NOCASE, email TEXT NOT NULL DEFAULT '',
            phone TEXT NOT NULL DEFAULT '', address TEXT NOT NULL DEFAULT '',
            terms INTEGER CHECK(terms BETWEEN 0 AND 3650), archived INTEGER NOT NULL DEFAULT 0,
            UNIQUE(kind,name)
        );
        CREATE TABLE IF NOT EXISTS document_items(
            document INTEGER NOT NULL REFERENCES documents(id), description TEXT NOT NULL,
            code TEXT NOT NULL REFERENCES accounts(code), quantity INTEGER NOT NULL CHECK(quantity>0),
            price INTEGER NOT NULL CHECK(price>0)
        );
        CREATE TABLE IF NOT EXISTS payments(
            id INTEGER PRIMARY KEY REFERENCES journal(id),
            document INTEGER NOT NULL REFERENCES documents(id),
            code TEXT NOT NULL REFERENCES accounts(code), cents INTEGER NOT NULL CHECK(cents>0),
            reference TEXT COLLATE NOCASE, UNIQUE(document,reference)
        );
    """)

    # Preserve the original party on each document even after a contact is renamed.
    with db:
        db.execute("BEGIN IMMEDIATE")
        if 'contact_id' not in {r[1] for r in db.execute("PRAGMA table_info(documents)")}:
            db.execute("ALTER TABLE documents ADD COLUMN contact_id INTEGER REFERENCES contacts(id)")
        db.execute("""INSERT OR IGNORE INTO contacts(kind,name)
                      SELECT kind,party FROM documents WHERE contact_id IS NULL ORDER BY id""")
        db.execute("""UPDATE documents SET contact_id=(SELECT c.id FROM contacts c
                      WHERE c.kind=documents.kind AND c.name=documents.party) WHERE contact_id IS NULL""")
        db.execute("CREATE UNIQUE INDEX IF NOT EXISTS bill_number ON documents(contact_id,number) WHERE kind='bill'")
        db.execute("DROP INDEX IF EXISTS vendor_no")


def save_contact(db, obj, field):
    kind = field(obj, 'kind', 8)
    if kind not in ('invoice','bill'):
        raise ValueError("Invalid contact type.")
    key = obj.get('id')
    if key is not None and (type(key) is not int or not 0 < key < 2**63 or not db.execute(
            "SELECT 1 FROM contacts WHERE id=? AND kind=?", (key,kind)).fetchone()):
        raise ValueError("Unknown contact.")
    if 'archived' in obj:
        if key is None or type(obj['archived']) is not bool:
            raise ValueError("Choose a contact to archive or restore.")
        db.execute("UPDATE contacts SET archived=? WHERE id=?", (obj['archived'],key))
        return
    name = field(obj,'name',100)
    values = [name]
    for attr, limit in [('email',254),('phone',50),('address',500)]:
        value = obj.get(attr,'')
        if not isinstance(value,str) or len(value)>limit:
            raise ValueError(f"Check {attr}.")
        values.append(value.strip())
    if values[1] and not re.fullmatch(r'[^@\s]+@[^@\s]+',values[1]):
        raise ValueError("Check the email address.")
    terms = obj.get('terms','')
    if not isinstance(terms,str) or (terms and (not re.fullmatch('[0-9]{1,4}',terms) or int(terms)>3650)):
        raise ValueError("Payment terms must be between 0 and 3650 days.")
    values.append(int(terms) if terms else None)
    if key is None:
        db.execute("INSERT INTO contacts(name,email,phone,address,terms,kind) VALUES(?,?,?,?,?,?)", (*values,kind))
    else:
        db.execute("UPDATE contacts SET name=?,email=?,phone=?,address=?,terms=? WHERE id=?", (*values,key))


def documents(db):
    docs = {r['id']: dict(r, total=str(r['total']), items=[], payments=[]) for r in db.execute(
        "SELECT d.*, j.day FROM documents d JOIN journal j ON d.id=j.id ORDER BY d.due,d.id")}
    for r in db.execute("SELECT * FROM document_items ORDER BY rowid"):
        docs[r['document']]['items'].append(dict(r,price=str(r['price'])))
    for r in db.execute("""SELECT p.*, j.day, j.memo FROM payments p JOIN journal j
                           ON p.id=j.id ORDER BY j.day,p.id"""):
        docs[r['document']]['payments'].append(dict(r,cents=str(r['cents'])))
    return list(docs.values())


def iso(value):
    if date.fromisoformat(value).isoformat() != value:
        raise ValueError("Use YYYY-MM-DD.")
    return value


def save(db, route, obj, field, amount, post):
    if route == '/contacts':
        return save_contact(db,obj,field)
    accounts = {r['code']:r for r in db.execute("""
        SELECT a.code,a.kind,coalesce(f.role,case when a.code in ('1000','1010')
        then 'Cash' else 'Review' end) role FROM accounts a LEFT JOIN flow_roles f ON f.code=a.code
    """)}
    cash = {code for code,a in accounts.items()
            if a['kind']=='Asset' and code!='1100' and a['role']=='Cash'}
    if route == '/documents':
        kind = field(obj,'kind',8)
        if kind not in ('invoice','bill'):
            raise ValueError("Choose an invoice or bill.")
        invoice = kind == 'invoice'
        number, party = field(obj,'number',40), field(obj,'party',100)
        contact = db.execute("SELECT * FROM contacts WHERE kind=? AND name=?", (kind,party)).fetchone()
        if contact and contact['archived']:
            raise ValueError("Restore the archived contact before adding documents.")
        if contact:
            contact_id, party = contact['id'], contact['name']
        else:
            contact_id = db.execute("INSERT INTO contacts(kind,name) VALUES(?,?)", (kind,party)).lastrowid
        issued, due = iso(field(obj,'date',10)), iso(field(obj,'due',10))
        if due < issued:
            raise ValueError("Due date cannot precede the issue date.")
        items = obj.get('items')
        if not isinstance(items,list) or not 1 <= len(items) <= 80:
            raise ValueError("Include 1–80 items.")
        saved, lines, total = [], {}, 0
        for item in items:
            code = field(item,'code',8)
            desc = field(item,'description',200)
            qty = field(item,'quantity',6)
            price = amount(item.get('price'))
            if not re.fullmatch('[1-9][0-9]{0,5}',qty) or not price:
                raise ValueError("Enter a positive whole quantity and positive unit price.")
            valid = ('Revenue',) if invoice else ('Expense','Asset')
            if code not in accounts or accounts[code]['kind'] not in valid or code in cash or code=='1100':
                raise ValueError("Choose revenue for invoices or an expense or noncash asset for bills.")
            value = int(qty)*price
            total += value
            if total > 999999999999:
                raise ValueError("Document total exceeds $9,999,999,999.99.")
            lines[code] = lines.get(code,0) + (-value if invoice else value)
            saved.append((desc,code,int(qty),price))
        lines['1100' if invoice else '2000'] = total if invoice else -total
        key = post(db,issued,f"{kind.title()} {number} · {party}",field(obj,'request_id',64),lines)
        db.execute("""INSERT INTO documents(id,kind,number,party,due,total,contact_id)
                      VALUES(?,?,?,?,?,?,?)""",(key,kind,number,party,due,total,contact_id))
        db.executemany("INSERT INTO document_items VALUES(?,?,?,?,?)",((key,*item) for item in saved))
        return

    key = obj.get('document') if isinstance(obj,dict) else None
    if type(key) is not int or not 0 < key < 2**63:
        raise ValueError("Choose a document.")
    doc = db.execute("SELECT d.*, j.day FROM documents d JOIN journal j ON d.id=j.id WHERE d.id=?",
                     (key,)).fetchone()
    if not doc:
        raise ValueError("Unknown document.")
    paid = db.execute("SELECT coalesce(sum(cents),0) FROM payments WHERE document=?", (key,)).fetchone()[0]
    incoming = doc['kind']=='invoice'
    control = '1100' if incoming else '2000'
    ref = obj.get('reference','')
    if not isinstance(ref,str) or len(ref)>80:
        raise ValueError("Use a reference up to 80 characters.")
    ref = ref.strip() or None
    existing = obj.get('existing')
    if existing is not None:
        if type(existing) is not int or not 0 < existing < 2**63:
            raise ValueError("Invalid journal entry.")
        rows = list(db.execute("""SELECT l.code,l.cents,j.day FROM journal j JOIN lines l ON j.id=l.entry
            WHERE j.id=? AND j.id NOT IN (SELECT id FROM payments UNION SELECT id FROM documents)""",
                               (existing,)))
        line = next((r for r in rows if r['code'] in cash),None)
        if len(rows)!=2 or not line or not any(r['code']==control for r in rows):
            raise ValueError("Choose an unused two-line cash and control account posting.")
        code, day = line['code'], line['day']
        value = line['cents'] if incoming else -line['cents']
    else:
        code = field(obj,'code',8)
        day = iso(field(obj,'date',10))
        value = amount(obj.get('amount'))
        if code not in cash:
            raise ValueError("Select a cash account.")
    if day < doc['day'] or day > date.today().isoformat():
        raise ValueError("Payment must be on or after the issue date and no later than today.")
    if value<=0 or value>doc['total']-paid:
        raise ValueError("Enter a positive amount no greater than the unpaid balance.")
    if existing is None:
        signed = value if incoming else -value
        memo = f"Payment · {doc['kind']} {doc['number']} · {doc['party']}"
        existing = post(db,day,memo,field(obj,'request_id',64),{code:signed,control:-signed})
    db.execute("INSERT INTO payments VALUES(?,?,?,?,?)",(existing,key,code,value,ref))
