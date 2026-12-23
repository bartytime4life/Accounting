"""Bills entered from Purchasing Manager's orders. The orders stay in its files. The books keep which order line each
bill item was for, and which vendor here is which vendor there."""
# An order can be billed once it has been sent to the vendor.
BILLABLE = ("issued", "in_transit", "partially_received", "received", "closed_short")

if __package__:
    from . import quantities
else:
    import quantities


def initialize(db):
    """Runs inside the caller's transaction."""
    # item is the position of the line on its bill, from 0.
    db.execute("""CREATE TABLE IF NOT EXISTS bill_orders(
        document INTEGER NOT NULL REFERENCES documents(id), item INTEGER NOT NULL,
        purchase_order TEXT NOT NULL, line INTEGER NOT NULL, PRIMARY KEY(document,item))""")
    db.execute("CREATE INDEX IF NOT EXISTS bill_orders_order ON bill_orders(purchase_order,line)")
    if "vendor" not in {r["name"] for r in db.execute("PRAGMA table_info(contacts)")}:
        db.execute("ALTER TABLE contacts ADD COLUMN vendor TEXT")  # Its number in Purchasing Manager.
    db.execute("CREATE UNIQUE INDEX IF NOT EXISTS contacts_vendor ON contacts(vendor) WHERE vendor IS NOT NULL")


def rows(db):
    return [dict(r) for r in db.execute("SELECT * FROM bill_orders ORDER BY document,item")]


def billed(db, order=None):
    """How many of each order line are on bills that aren't void."""
    counts = {}
    for r in db.execute("""SELECT o.purchase_order, o.line, i.quantity FROM bill_orders o JOIN documents d ON d.id=o.document
            JOIN (SELECT document, quantity, row_number() OVER (PARTITION BY document ORDER BY rowid)-1 item FROM document_items
                  WHERE document IN (SELECT document FROM bill_orders)) i ON i.document=o.document AND i.item=o.item
            WHERE d.void_entry IS NULL AND (?1 IS NULL OR o.purchase_order=?1)""", (order,)):
        key = r["purchase_order"], r["line"]
        counts[key] = counts.get(key, 0) + r["quantity"]
    return counts


def limit(order, line):
    """The most that can be billed. Nothing more is coming on an order that was closed short."""
    return line["received_qty"] if order["status"] == "closed_short" else line["qty"]


def orders(db, shared):
    """Every order that can be billed, with what was received and billed, and any problem reading them."""
    counts, vendors = billed(db), shared["records"]["vendor"]
    contacts = {r["vendor"]: r["id"] for r in db.execute("SELECT id,vendor FROM contacts WHERE vendor IS NOT NULL")}
    found = []
    for key, order in shared["records"]["purchase_order"].items():
        if order["status"] not in BILLABLE:
            continue
        vendor = vendors.get(order["vendor"], {})
        found.append(dict(
            id=key, status=order["status"], due=order["due_date"], vendor=order["vendor"], party=vendor.get("name", order["vendor"]),
            terms=vendor.get("terms_days"), contact=contacts.get(order["vendor"]),
            lines=[dict(line=l["line"], item=l["item"], description=str(l.get("description") or l["item"] or "Item")[:200],
                        limit=limit(order, l), received=l["received_qty"], price=str(l["price"]), billed=counts.get((key, l["line"]), 0))
                   for l in order["lines"]]))
    return dict(orders=found, problems=shared["problems"])


def link(db, key, contact, obj, shared):
    """Tie a bill that was just added to its order. Raises to refuse the whole bill."""
    order = shared["records"]["purchase_order"].get(obj["order"]) if shared and isinstance(obj["order"], str) else None
    if not order or order["status"] not in BILLABLE:
        raise ValueError("That order can't be billed. Reload to see the latest orders.")
    row = db.execute("SELECT name,vendor FROM contacts WHERE id=?", (contact,)).fetchone()
    other = db.execute("SELECT name FROM contacts WHERE vendor=? AND id!=?", (order["vendor"], contact)).fetchone()
    if other:
        raise ValueError(f"This order is from {other['name']}. Use that vendor.")
    if row["vendor"] and row["vendor"] != order["vendor"]:
        raise ValueError(f"This order is not from {row['name']}. Use the order's vendor.")
    lines, chosen = {l["line"]: l for l in order["lines"]}, {}
    for item, entry in enumerate(obj["items"]):
        line = entry.get("line")
        if line is None:
            continue  # Shipping, or anything else that wasn't ordered.
        if type(line) is not int or line not in lines or line in chosen.values():
            raise ValueError("Use each line of the order once.")
        if quantities.read(entry["quantity"].strip())[1] != 1:
            raise ValueError("Bill whole quantities of what was ordered.")
        chosen[item] = line
    if not chosen:
        raise ValueError("Include at least one line of the order, or enter the bill without it.")
    db.execute("UPDATE contacts SET vendor=? WHERE id=?", (order["vendor"], contact))
    db.executemany("INSERT INTO bill_orders VALUES(?,?,?,?)", ((key, item, obj["order"], line) for item, line in chosen.items()))
    counts = billed(db, obj["order"])
    for line in chosen.values():
        most, total = limit(order, lines[line]), counts[obj["order"], line]
        if total > most:
            name = lines[line].get("description") or lines[line]["item"]
            raise ValueError(f"This would bill {total:,} of “{name}”, but only {most:,} "
                             + ("were received before the order was closed." if order["status"] == "closed_short" else "were ordered."))
