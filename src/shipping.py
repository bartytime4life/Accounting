"""Invoices entered from Shipping & Receiving's shipments. The shipments stay in its files, and the prices agreed come
from Production Demand Desk. The books keep which shipment line each invoice item was for, and which returned units each credit was for."""
from datetime import date

SENT = ("shipped", "delivered")
INVOICE_DAYS = 5  # The same as shipment_without_invoice_days in docs/alignment/reconciliation.json. A test compares them.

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
    # item is the position of the invoice line, as in credit_items.
    db.execute("""CREATE TABLE IF NOT EXISTS return_credits(
        credit INTEGER NOT NULL REFERENCES credits(id), item INTEGER NOT NULL, quantity INTEGER NOT NULL CHECK(quantity>0), PRIMARY KEY(credit,item))""")
    # Someone decided the rest needs no invoice or credit. It opens again when the units change.
    db.execute("""CREATE TABLE IF NOT EXISTS closed_shipments(
        shipment TEXT PRIMARY KEY, to_invoice INTEGER NOT NULL, to_credit INTEGER NOT NULL, reason TEXT NOT NULL,
        closed TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""")
    if "customer" not in {r["name"] for r in db.execute("PRAGMA table_info(contacts)")}:
        db.execute("ALTER TABLE contacts ADD COLUMN customer TEXT")  # Its number in the other apps, once customers are shared.
    db.execute("CREATE UNIQUE INDEX IF NOT EXISTS contacts_customer ON contacts(customer) WHERE customer IS NOT NULL")


def rows(db):
    return [dict(r) for r in db.execute("SELECT * FROM invoice_shipments ORDER BY document,item")]


def credits(db):
    return [dict(r) for r in db.execute("SELECT c.document, r.credit, r.item, r.quantity FROM return_credits r JOIN credits c ON c.id=r.credit ORDER BY r.credit,r.item")]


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


def credited(db, document):
    """How many returned units were credited on each item of this invoice."""
    return {r["item"]: r["n"] for r in db.execute("""SELECT r.item, sum(r.quantity) n
        FROM return_credits r JOIN credits c ON c.id=r.credit WHERE c.document=? GROUP BY r.item""", (document,))}


def returned(shared):
    """Match active customer returns to the original lines, including damaged units."""
    counts, arrivals, problems = {}, {}, {}
    sent = {(key, line["line"]): line for key, shipment in shared["records"]["shipment"].items()
            if shipment["kind"] == "sale" for line in shipment["lines"]}
    for number, arrival in shared["records"]["arrival"].items():
        if arrival["kind"] != "customer_return" or arrival["status"] != "recorded":
            continue
        shipment = arrival["shipment"]
        arrivals.setdefault(shipment, []).append(number)
        for line in arrival["lines"]:
            key = shipment, line["po_line"]
            original = sent.get(key)
            total = counts.get(key, 0) + line["qty"]
            if (not original or original["item"] != line["item"] or total > original["qty"]
                    or line.get("demand_signal") is not None and line["demand_signal"] != original["demand_signal"]):
                problems[shipment] = f"Check return {number} against the items and quantities on shipment {shipment}."
                continue
            counts[key] = total
    return counts, arrivals, problems


def units_by_line(db, shared, shipment=None):
    """Use the same counts for the list and for postings inside the books transaction."""
    back, arrivals, problems = returned(shared)
    if shipment in problems:
        raise ValueError(problems[shipment])
    counts = invoiced(db, shipment)
    done = {(r["shipment"], r["line"]): r["n"] for r in db.execute("""
        SELECT s.shipment, s.line, sum(r.quantity) n FROM return_credits r
        JOIN credits c ON c.id=r.credit JOIN invoice_shipments s ON s.document=c.document AND s.item=r.item
        WHERE ?1 IS NULL OR s.shipment=?1 GROUP BY s.shipment,s.line""", (shipment,))}
    records = shared["records"]["shipment"]
    result = {}
    for key in records if shipment is None else [shipment]:
        for line in records[key]["lines"]:
            index = key, line["line"]
            result[index] = dict(sent=line["qty"], returned=back.get(index, 0), invoiced=counts.get(index, 0), credited=done.get(index, 0))
    return result, arrivals, problems


def units_left(line):
    """Positive units can be invoiced. Negative units need a return credit."""
    return line["sent"] - line["returned"] - line["invoiced"] + line["credited"]


def left(lines):
    """Units that still need an invoice, and units on an invoice that still need a credit. Units sent back before they were
    invoiced need neither."""
    over = [units_left(line) for line in lines]
    return sum(max(0, n) for n in over), sum(max(0, -n) for n in over)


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


def shipments(db, shared, today=None):
    """Every shipment to a customer that left, and any cancelled one that is still on an invoice."""
    counts, arrivals, problems = units_by_line(db, shared)
    signals, found, today = shared["records"]["demand_signal"], [], today or date.today()
    settled = {r["shipment"]: r for r in db.execute("SELECT * FROM closed_shipments")}
    for key, sent in shared["records"]["shipment"].items():
        lines, references = [], set()
        for line in sent["lines"]:
            sale = signals.get(line["demand_signal"])
            warning = sale_warning(sale, line, sent["customer"])
            item = dict(counts[key, line["line"]], line=line["line"], item=line["item"], sale=line["demand_signal"],
                        price=None, description=str(line.get("description") or line["item"])[:200])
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
        contact, (to_invoice, to_credit) = customer(db, sent["customer"]), left(lines)
        closed, days = settled.get(key), (today - date.fromisoformat(sent["shipped_date"])).days if sent["shipped_date"] else 0
        closed = closed and (closed["to_invoice"], closed["to_credit"]) == (to_invoice, to_credit) and closed["reason"]
        reference = references.pop()[:60] if len(references) == 1 else None
        found.append(dict(id=key, cancelled=wrong, date=sent["shipped_date"], customer=sent["customer"], contact=contact and contact["id"],
                          party=contact["name"] if contact else None, terms=contact and contact["terms"], address=sent["ship_to"],
                          reference=reference, carrier=sent["carrier"], tracking=sent["tracking"], lines=lines, to_invoice=to_invoice, to_credit=to_credit,
                          returns=arrivals.get(key, []), problem=problems.get(key),
                          closed=closed or None, late=days if to_invoice and not closed and not wrong and days > INVOICE_DAYS else None))
    return dict(shipments=found, problems=shared["problems"], blocked=bool(shared.get("shipping_problems")))


def require_shipping(shared):
    # Sale prices are optional. Missing shipping batches could hide a return or its cancellation.
    if not shared or shared.get("shipping_problems"):
        raise ValueError("Ledger can't verify shipments and returns. Check Shipping & Receiving and reload.")


def link(db, key, contact, obj, shared):
    """Tie an invoice that was just added to its shipment. Raises to refuse the whole invoice."""
    require_shipping(shared)
    sent = shared["records"]["shipment"].get(obj["shipment"]) if isinstance(obj["shipment"], str) else None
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
    counts, _, _ = units_by_line(db, shared, obj["shipment"])
    for line in chosen.values():
        units = counts[obj["shipment"], line]
        if units_left(units) < 0:
            name = lines[line].get("description") or lines[line]["item"]
            if units["returned"] or units["credited"]:
                raise ValueError(f"This would invoice too many of “{name}” after returns and credits. Reload to see the latest quantities.")
            raise ValueError(f"This would invoice {units['invoiced']:,} of “{name}”, but only {units['sent']:,} were shipped.")


def close(db, obj, shared, field):
    """Someone decided what is left of a shipment needs no invoice or credit."""
    key, reason = field(obj, "shipment", 20), field(obj, "reason", 200)
    require_shipping(shared)
    found = next((s for s in shipments(db, shared)["shipments"] if s["id"] == key), None)
    if found and found["problem"]:
        raise ValueError(found["problem"])
    if not found or found["cancelled"] or found["closed"] or not (found["to_invoice"] or found["to_credit"]):
        raise ValueError("Nothing is left to settle on that shipment. Reload to see the latest shipments.")
    if (found["to_invoice"] and found["to_credit"]) or "to_invoice" in obj or "to_credit" in obj:
        if any(type(obj.get(k)) is not int or obj[k] != found[k] for k in ("to_invoice", "to_credit")):
            raise ValueError("Reload and check both the invoice and credit quantities before closing this shipment.")
    db.execute("INSERT OR REPLACE INTO closed_shipments(shipment,to_invoice,to_credit,reason) VALUES(?,?,?,?)",
               (key, found["to_invoice"], found["to_credit"], reason))
    return key


def credit(db, key, document, units, shared):
    """Keep which returned units a credit was for. units is a list of the invoice's items with a whole quantity."""
    if not isinstance(units, list) or not units:
        raise ValueError("Choose what was returned.")
    require_shipping(shared)
    linked = {r["item"]: r for r in db.execute("""
        SELECT s.item,s.shipment,s.line,i.quantity,i.price,c.cents FROM invoice_shipments s
        JOIN (SELECT quantity,price,row_number() OVER (ORDER BY rowid)-1 item FROM document_items WHERE document=?1) i ON i.item=s.item
        JOIN credit_items c ON c.credit=?2 AND c.item=s.item WHERE s.document=?1""", (document, key))}
    already, counts = credited(db, document), None
    for unit in units:
        item, quantity = (unit.get("item"), unit.get("quantity")) if isinstance(unit, dict) else (None, None)
        row = linked.get(item) if type(item) is int else None
        if not row:
            raise ValueError("Only shipped items that are being credited can be returned.")
        if type(quantity) is not int or not 0 < quantity <= row["quantity"] - already.get(item, 0):
            raise ValueError("That is more than is left to credit on the invoice.")
        if db.execute("SELECT 1 FROM return_credits WHERE credit=? AND item=?", (key, item)).fetchone():
            raise ValueError("Choose each item once.")
        shipment = row["shipment"]
        sent = shared["records"]["shipment"].get(shipment)
        if not sent or sent["kind"] != "sale" or sent["status"] not in SENT:
            raise ValueError("This shipment can't be credited. Reload to see the latest shipments.")
        if counts is None:
            counts, _, _ = units_by_line(db, shared, shipment)
        line = counts.get((shipment, row["line"]))
        if not line or quantity > -units_left(line):
            raise ValueError("That is more than is left to credit for this return. Reload to see the latest quantities.")
        if row["cents"] > quantity * row["price"]:
            raise ValueError("The return credit exceeds the invoice price of the returned units. Enter any other adjustment separately.")
        db.execute("INSERT INTO return_credits VALUES(?,?,?)", (key, item, quantity))
