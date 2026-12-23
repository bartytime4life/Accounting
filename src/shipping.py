"""Invoices entered from Shipping & Receiving's shipments. The shipments stay in its files, and the prices agreed come
from Production Demand Desk. The books keep which shipment line each invoice item was for."""
SENT = ("shipped", "delivered")

if __package__:
    from . import quantities
else:
    import quantities


def initialize(db):
    """Runs inside the caller's transaction."""
    # item is the position of the line on its invoice, from 0.
    db.execute("""CREATE TABLE IF NOT EXISTS invoice_shipments(
        document INTEGER NOT NULL REFERENCES documents(id), item INTEGER NOT NULL,
        shipment TEXT NOT NULL, line INTEGER NOT NULL, PRIMARY KEY(document,item))""")
    db.execute("CREATE INDEX IF NOT EXISTS invoice_shipments_shipment ON invoice_shipments(shipment,line)")
    if "customer" not in {r["name"] for r in db.execute("PRAGMA table_info(contacts)")}:
        db.execute("ALTER TABLE contacts ADD COLUMN customer TEXT")  # Its number in the other apps, once customers are shared.
    db.execute("CREATE UNIQUE INDEX IF NOT EXISTS contacts_customer ON contacts(customer) WHERE customer IS NOT NULL")


def rows(db):
    return [dict(r) for r in db.execute("SELECT * FROM invoice_shipments ORDER BY document,item")]


def customer(db, number):
    """The customer here with that number, or None."""
    return db.execute("SELECT id,name,terms FROM contacts WHERE customer=?", (number,)).fetchone()


def invoiced(db, shipment=None):
    """How many of each shipment line are on invoices that aren't void."""
    counts = {}
    for r in db.execute("""SELECT s.shipment, s.line, i.quantity FROM invoice_shipments s JOIN documents d ON d.id=s.document
            JOIN (SELECT document, quantity, row_number() OVER (PARTITION BY document ORDER BY rowid)-1 item FROM document_items
                  WHERE document IN (SELECT document FROM invoice_shipments)) i ON i.document=s.document AND i.item=s.item
            WHERE d.void_entry IS NULL AND (?1 IS NULL OR s.shipment=?1)""", (shipment,)):
        key = r["shipment"], r["line"]
        counts[key] = counts.get(key, 0) + r["quantity"]
    return counts


def sale_warning(sale, line, customer_number):
    """Only a matching sale can supply the price and the customer's order number."""
    if not sale:
        return "Ledger couldn't find the sale in Production Demand Desk."
    if sale["kind"] != "sale":
        return "The linked record isn't a sale."
    if sale["status"] not in ("confirmed", "fulfilled"):
        return "The sale was cancelled." if sale["status"] == "cancelled" else "The sale is still a draft."
    if line["stock_module"] != "desk":
        return "The shipment uses stock from another app."
    if sale["item"] != line["item"]:
        return "The sale lists a different item."
    # Shipping can choose the customer when the sale didn't name one.
    if sale.get("customer") is not None and sale["customer"] != customer_number:
        return "The sale names a different customer."


def shipments(db, shared):
    """Every shipment to a customer that left, and any cancelled one that is still on an invoice."""
    counts, signals, found = invoiced(db), shared["records"]["demand_signal"], []
    for key, sent in shared["records"]["shipment"].items():
        lines, references = [], set()
        for line in sent["lines"]:
            sale = signals.get(line["demand_signal"])
            warning = sale_warning(sale, line, sent["customer"])
            item = dict(line=line["line"], item=line["item"], sale=line["demand_signal"], sent=line["qty"],
                        invoiced=counts.get((key, line["line"]), 0), price=None, description=(line.get("description") or line["item"])[:200])
            if warning:
                item["warning"] = warning
            else:
                if sale.get("price"):
                    item["price"] = str(sale["price"])
                reference = sale.get("order_reference")
                if isinstance(reference, str) and reference.strip():
                    references.add(reference.strip())
            lines.append(item)
        wrong = sent["status"] == "cancelled" and any(l["invoiced"] for l in lines)
        if sent["kind"] != "sale" or not (sent["status"] in SENT or wrong):
            continue
        contact = customer(db, sent["customer"])
        reference = references.pop()[:60] if len(references) == 1 else None
        found.append(dict(id=key, cancelled=wrong, date=sent["shipped_date"], customer=sent["customer"], contact=contact and contact["id"],
                          party=contact["name"] if contact else None, terms=contact and contact["terms"], address=sent["ship_to"],
                          reference=reference, carrier=sent["carrier"], tracking=sent["tracking"], lines=lines))
    return dict(shipments=found, problems=shared["problems"])


def link(db, key, contact, obj, shared):
    """Tie an invoice that was just added to its shipment. Raises to refuse the whole invoice."""
    sent = shared["records"]["shipment"].get(obj["shipment"]) if shared and isinstance(obj["shipment"], str) else None
    if not sent or sent["status"] not in SENT or sent["kind"] != "sale":
        raise ValueError("That shipment can't be invoiced. Reload to see the latest shipments.")
    owner = customer(db, sent["customer"])
    if owner and owner["id"] != contact:
        raise ValueError(f"This shipment went to {owner['name']}. Use that customer.")
    lines, chosen = {l["line"]: l for l in sent["lines"]}, {}
    for item, entry in enumerate(obj["items"]):
        line = entry.get("line")
        if line is None:
            continue  # Freight, or anything else that wasn't shipped.
        if type(line) is not int or line not in lines or line in chosen.values():
            raise ValueError("Use each line of the shipment once.")
        if quantities.read(entry["quantity"].strip())[1] != 1:
            raise ValueError("Invoice whole quantities of what was shipped.")
        chosen[item] = line
    if not chosen:
        raise ValueError("Include at least one line of the shipment, or enter the invoice without it.")
    db.executemany("INSERT INTO invoice_shipments VALUES(?,?,?,?)", ((key, item, obj["shipment"], line) for item, line in chosen.items()))
    counts = invoiced(db, obj["shipment"])
    for line in chosen.values():
        if counts[obj["shipment"], line] > lines[line]["qty"]:
            name = lines[line].get("description") or lines[line]["item"]
            raise ValueError(f"This would invoice {counts[obj['shipment'], line]:,} of “{name}”, but only {lines[line]['qty']:,} were shipped.")
