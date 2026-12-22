"""Invoice and bill subledgers. Each document and payment references a journal entry.

A payment that covers several documents has one journal entry and one payments row for each document."""
import re
from datetime import date

if __package__:
    from . import contacts, tax
else:
    import contacts
    import tax


def initialize(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS documents(
            id INTEGER PRIMARY KEY REFERENCES journal(id),
            kind TEXT NOT NULL CHECK(kind IN ('invoice','bill')),
            number TEXT NOT NULL COLLATE NOCASE, party TEXT NOT NULL COLLATE NOCASE,
            due TEXT NOT NULL, total INTEGER NOT NULL CHECK(total>0)
        );
        CREATE UNIQUE INDEX IF NOT EXISTS invoice_no ON documents(number) WHERE kind='invoice';
        CREATE TABLE IF NOT EXISTS document_items(
            document INTEGER NOT NULL REFERENCES documents(id), description TEXT NOT NULL,
            code TEXT NOT NULL REFERENCES accounts(code), quantity INTEGER NOT NULL CHECK(quantity>0),
            price INTEGER NOT NULL CHECK(price>0)
        );
        CREATE TABLE IF NOT EXISTS letterhead(
            id INTEGER PRIMARY KEY CHECK(id=1), name TEXT NOT NULL, address TEXT NOT NULL,
            email TEXT NOT NULL, phone TEXT NOT NULL, payment TEXT NOT NULL
        );
    """)


PAYMENTS = """(id INTEGER NOT NULL REFERENCES journal(id), document INTEGER NOT NULL REFERENCES documents(id),
    code TEXT NOT NULL REFERENCES accounts(code), cents INTEGER NOT NULL CHECK(cents>0),
    reference TEXT COLLATE NOCASE, PRIMARY KEY(id,document), UNIQUE(document,reference))"""


def initialize_payments(db):
    """Create the table within the caller's transaction, or rebuild one that allowed a single document per payment."""
    keys = [r["name"] for r in db.execute("PRAGMA table_info(payments)") if r["pk"]]
    if not keys:
        db.execute("CREATE TABLE payments" + PAYMENTS)
    elif keys == ["id"]:
        db.execute("CREATE TABLE payments_new" + PAYMENTS)
        db.execute("INSERT INTO payments_new SELECT id,document,code,cents,reference FROM payments")
        db.execute("DROP TABLE payments")
        db.execute("ALTER TABLE payments_new RENAME TO payments")


def documents(db):
    docs = {r['id']: dict(r, total=str(r['total']), tax=str(r['tax']), items=[], payments=[]) for r in db.execute(
        """SELECT d.*, j.day, v.day void_day, o.entry IS NOT NULL opening FROM documents d
           JOIN journal j ON d.id=j.id LEFT JOIN journal v ON v.id=d.void_entry
           LEFT JOIN opening_entries o ON o.entry=d.id ORDER BY d.due,d.id""")}
    for r in db.execute("SELECT * FROM document_items ORDER BY rowid"):
        docs[r['document']]['items'].append(dict(r,price=str(r['price'])))
    for r in db.execute("""SELECT p.*, j.day, j.memo FROM payments p JOIN journal j
                           ON p.id=j.id ORDER BY j.day,p.id"""):
        docs[r['document']]['payments'].append(dict(r,cents=str(r['cents'])))
    return list(docs.values())


# How an opening balance describes an invoice from before Ledger. Its journal date is the opening
# date, so this is the only record of when the customer was actually billed.
CARRIED = "Unpaid balance brought forward. Originally issued "


def letterhead(db):
    """What the business prints on its invoices, or None until it's filled in."""
    row = db.execute("SELECT name,address,email,phone,payment FROM letterhead").fetchone()
    return dict(row) if row else None


def save_letterhead(db, obj, field):
    name = field(obj,'name',100)
    rest = [contacts.optional(obj,key,limit) for key,limit in (('address',300),('email',254),('phone',40),('payment',600))]
    if rest[1] and '@' not in rest[1]:
        raise ValueError("Enter a valid email address.")
    db.execute("""INSERT INTO letterhead VALUES(1,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET name=excluded.name,
                  address=excluded.address,email=excluded.email,phone=excluded.phone,payment=excluded.payment""",(name,*rest))


def carried_date(db, key, description):
    """When an invoice from before Ledger was issued. None for one posted here."""
    if description.startswith(CARRIED) and db.execute("SELECT 1 FROM opening_entries WHERE entry=?",(key,)).fetchone():
        return description[len(CARRIED):].rstrip('.')
    return None


# How late money is, in the order shown. Each group ends at this many days late. The browser has the same list.
AGES = (("Not due yet",0),("1-30 days late",30),("31-60 days late",60),("61-90 days late",90),("Over 90 days late",None))


def statement(db, obj, field):
    """Every invoice a customer still owes on, and how late each one is on the date given."""
    key, day = obj.get('contact') if isinstance(obj,dict) else None, date.fromisoformat(iso(field(obj,'date',10)))
    # Balances are today's, so only allow for the browser being in another time zone.
    if abs((day-date.today()).days) > 1:
        raise ValueError("A statement shows what is owed today. Check this computer's date.")
    contact = db.execute("SELECT name,address,email FROM contacts WHERE id=? AND kind='customer'",
                         (key,)).fetchone() if type(key) is int and 0 < key < 2**63 else None
    if not contact:
        raise ValueError("Unknown customer.")
    invoices, aging = [], [0]*len(AGES)
    for r in list(db.execute("""SELECT d.id,d.number,d.due,d.total,j.day,
            (SELECT coalesce(sum(cents),0) FROM payments WHERE document=d.id) paid,
            (SELECT description FROM document_items WHERE document=d.id ORDER BY rowid LIMIT 1) description
            FROM documents d JOIN journal j ON j.id=d.id
            WHERE d.contact=? AND d.kind='invoice' AND d.void_entry IS NULL ORDER BY d.due,d.id""",(key,))):
        if r['paid'] >= r['total']:
            continue
        late = max(0,(day-date.fromisoformat(r['due'])).days)
        aging[next(i for i,(_,end) in enumerate(AGES) if end is None or late<=end)] += r['total']-r['paid']
        invoices.append(dict(number=r['number'],issued=carried_date(db,r['id'],r['description']) or r['day'],
                             due=r['due'],late=late,total=r['total'],paid=r['paid']))
    if not invoices:
        raise ValueError(f"{contact['name']} doesn't owe anything.")
    return dict(party=contact['name'],address=contact['address'],email=contact['email'],date=day.isoformat(),
                invoices=invoices,aging=[(label,cents) for (label,_),cents in zip(AGES,aging)],balance=sum(aging))


def invoice(db, key):
    """One invoice with everything its PDF shows."""
    doc = db.execute("""SELECT d.*, j.day, c.address, c.email FROM documents d JOIN journal j ON j.id=d.id
                        LEFT JOIN contacts c ON c.id=d.contact WHERE d.id=? AND d.kind='invoice'""",
                     (key,)).fetchone() if type(key) is int and 0 < key < 2**63 else None
    if not doc:
        raise ValueError("Unknown invoice.")
    paid = db.execute("SELECT coalesce(sum(cents),0) FROM payments WHERE document=?",(key,)).fetchone()[0]
    items = [dict(r) for r in db.execute(
        "SELECT description,quantity,price FROM document_items WHERE document=? ORDER BY rowid",(key,))]
    carried = carried_date(db,key,items[0]['description'])
    if carried:
        items[0]['description'] = "Unpaid balance brought forward"
    return dict(number=doc['number'],party=doc['party'],issued=carried or doc['day'],due=doc['due'],address=doc['address'] or '',
                email=doc['email'] or '',total=doc['total'],tax=doc['tax'],tax_name=doc['tax_name'],tax_rate=doc['tax_rate'],
                paid=paid,void=bool(doc['void_entry']),balance=0 if doc['void_entry'] else doc['total']-paid,
                items=items)


def iso(value):
    if date.fromisoformat(value).isoformat() != value:
        raise ValueError("Use YYYY-MM-DD.")
    return value


def save(db, route, obj, field, amount, post):
    if route == '/void':
        return void(db, obj, field, post)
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
        issued, due = iso(field(obj,'date',10)), iso(field(obj,'due',10))
        if due < issued:
            raise ValueError("Due date cannot precede the issue date.")
        items = obj.get('items')
        if not isinstance(items,list) or not 1 <= len(items) <= 80:
            raise ValueError("Include 1–80 items.")
        saved, lines, total, base = [], {}, 0, 0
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
            taxable = invoice and item.get('taxable') is True
            base += value if taxable else 0
            saved.append((desc,code,int(qty),price,taxable))
        contact, taxed, rate = contacts.find(db,kind,party), 0, None
        if obj.get('tax_rate') is not None:
            key = obj['tax_rate']
            rate = db.execute("SELECT name,rate FROM tax_rates WHERE id=? AND active",(key,)).fetchone() \
                if invoice and type(key) is int and 0 < key < 2**63 else None
            if not rate:
                raise ValueError("Choose a current sales tax rate.")
            if db.execute("SELECT exempt FROM contacts WHERE id=?",(contact,)).fetchone()[0]:
                raise ValueError(f"{party} is marked exempt from sales tax.")
            if not base:
                raise ValueError("Mark at least one item as taxable, or choose no sales tax.")
            taxed = tax.amount(base,rate['rate'])
            total += taxed
            if taxed:
                lines[tax.account(db)] = -taxed
        elif base:
            raise ValueError("Choose a sales tax rate for the taxable items.")
        lines['1100' if invoice else '2000'] = total if invoice else -total
        key = post(db,issued,f"{kind.title()} {number} · {party}",field(obj,'request_id',64),lines)
        db.execute("""INSERT INTO documents(id,kind,number,party,due,total,contact,tax,tax_name,tax_rate)
                      VALUES(?,?,?,?,?,?,?,?,?,?)""",(key,kind,number,party,due,total,contact,taxed,
                                                     rate and rate['name'],rate and rate['rate']))
        db.executemany("""INSERT INTO document_items(document,description,code,quantity,price,taxable)
                          VALUES(?,?,?,?,?,?)""",((key,*item) for item in saved))
        return

    pay(db, obj, field, amount, post, cash)


def pay(db, obj, field, amount, post, cash):
    """Record one payment, or link one already in the journal, against one or more of a contact's documents."""
    applies = obj.get('applies') if isinstance(obj,dict) else None
    if applies is None:
        applies = [obj]  # A single document, with its amount beside the other fields.
    if not isinstance(applies,list) or not 1 <= len(applies) <= 200:
        raise ValueError("Choose 1–200 invoices or bills.")
    docs = []
    for item in applies:
        key = item.get('document') if isinstance(item,dict) else None
        if type(key) is not int or not 0 < key < 2**63:
            raise ValueError("Choose a document.")
        doc = db.execute("""SELECT d.*, j.day, c.name, (SELECT coalesce(sum(cents),0) FROM payments WHERE document=d.id) paid
                            FROM documents d JOIN journal j ON d.id=j.id JOIN contacts c ON c.id=d.contact WHERE d.id=?""",
                         (key,)).fetchone()
        if not doc:
            raise ValueError("Unknown document.")
        if doc['void_entry']:
            raise ValueError("This document is void.")
        docs.append(doc)
    if len({d['id'] for d in docs}) != len(docs):
        raise ValueError("List each invoice or bill once.")
    if len({(d['kind'],d['contact']) for d in docs}) != 1:
        raise ValueError("One payment can only cover invoices for one customer or bills from one vendor.")
    incoming = docs[0]['kind']=='invoice'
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
        total = line['cents'] if incoming else -line['cents']
        values = [total] if 'applies' not in obj else [amount(item.get('amount')) for item in applies]
        if sum(values) != total:
            raise ValueError("The amounts must add up to the payment you selected.")
    else:
        code = field(obj,'code',8)
        day = iso(field(obj,'date',10))
        values = [amount(item.get('amount')) for item in applies]
        if code not in cash:
            raise ValueError("Select a cash account.")
    for doc,value in zip(docs,values):
        name = f"{doc['kind']} {doc['number']}"
        if day < doc['day'] or day > date.today().isoformat():
            raise ValueError(f"Payment must be on or after the issue date of {name} and no later than today.")
        if value<=0 or value>doc['total']-doc['paid']:
            raise ValueError(f"Enter a positive amount no greater than the unpaid balance of {name}.")
    if existing is None:
        signed = sum(values) if incoming else -sum(values)
        if len(docs) == 1:
            memo = f"Payment · {docs[0]['kind']} {docs[0]['number']} · {docs[0]['party']}"
        else:
            memo = f"Payment · {docs[0]['kind']}s {', '.join(d['number'] for d in docs)} · {docs[0]['name']}"
            if len(memo) > 200:
                memo = f"Payment · {len(docs)} {docs[0]['kind']}s · {docs[0]['name']}"
        existing = post(db,day,memo,field(obj,'request_id',64),{code:signed,control:-signed})
    db.executemany("INSERT INTO payments(id,document,code,cents,reference) VALUES(?,?,?,?,?)",
                   ((existing,doc['id'],code,value,ref) for doc,value in zip(docs,values)))


def void(db, obj, field, post):
    """Reverse a mistaken document with a second entry. Both stay in the journal."""
    key = obj.get('document') if isinstance(obj,dict) else None
    doc = db.execute("SELECT d.*, j.day FROM documents d JOIN journal j ON d.id=j.id WHERE d.id=?",
                     (key,)).fetchone() if type(key) is int and 0 < key < 2**63 else None
    if not doc:
        raise ValueError("Unknown document.")
    if doc['void_entry']:
        raise ValueError("This document is already void.")
    if db.execute("SELECT 1 FROM payments WHERE document=?",(key,)).fetchone():
        raise ValueError("A payment is recorded against this document, so it cannot be voided.")
    if db.execute("SELECT 1 FROM opening_entries WHERE entry=?",(key,)).fetchone():
        raise ValueError("This came from opening balances. Undo those to correct it.")
    day = iso(field(obj,'date',10))
    if day < doc['day'] or day > date.today().isoformat():
        raise ValueError("Void it on or after the issue date and no later than today.")
    lines = {r['code']:-r['cents'] for r in db.execute("SELECT code,cents FROM lines WHERE entry=?",(key,))}
    entry = post(db,day,f"Void · {doc['kind'].title()} {doc['number']} · {doc['party']}",field(obj,'request_id',64),lines)
    db.execute("UPDATE documents SET void_entry=? WHERE id=?",(entry,key))
