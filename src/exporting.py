"""Everything in a set of books as spreadsheets in one ZIP file, for an accountant or to move elsewhere."""
import csv
import re
from datetime import date
from io import StringIO
from tempfile import TemporaryFile
from zipfile import ZIP_DEFLATED, ZipFile

if __package__:
    from . import billing, receipts
    from .quantities import AMOUNT, NUMBER
else:
    import billing
    import receipts
    from quantities import AMOUNT, NUMBER

DOCUMENTS = f"""SELECT d.id "Entry", d.number "Number", d.party "{{party}}", j.day "Issued", d.due "Due", d.total-d.tax "$Before tax",
    coalesce(d.tax_name,'') "Sales tax rate", d.tax "$Sales tax", d.total "$Total", {billing.PAID} "$Paid less refunds", {billing.CREDITED} "$Credited",
    CASE WHEN v.id IS NULL THEN d.total-{billing.PAID}-{billing.CREDITED} ELSE 0 END "$Balance", coalesce(v.day,'') "Voided",
    CASE WHEN o.entry IS NULL THEN '' ELSE 'Yes' END "Opening balance"
    FROM documents d JOIN journal j ON j.id=d.id LEFT JOIN journal v ON v.id=d.void_entry
    LEFT JOIN opening_entries o ON o.entry=d.id WHERE d.kind='{{kind}}' ORDER BY j.day,d.id"""

# File name, what it holds, and its rows. A heading that starts with $ is an amount in cents.
SHEETS = (
    ("journal", "Every entry, with one row for each account it touches", """SELECT j.id "Entry", j.day "Date", j.memo "Description",
        l.code "Account code", a.name "Account", max(l.cents,0) "$Debit", max(-l.cents,0) "$Credit",
        CASE WHEN o.entry IS NULL THEN '' ELSE 'Yes' END "Opening balance", j.created "Recorded (UTC)"
        FROM journal j JOIN lines l ON l.entry=j.id JOIN accounts a ON a.code=l.code
        LEFT JOIN opening_entries o ON o.entry=j.id ORDER BY j.day,j.id,l.rowid"""),
    ("accounts", "The chart of accounts. Balances are debits less credits, for all dates", """SELECT a.code "Code", a.name "Account", a.kind "Type",
        coalesce(f.role,'') "Cash flow classification", (SELECT coalesce(sum(cents),0) FROM lines WHERE code=a.code) "$Balance"
        FROM accounts a LEFT JOIN flow_roles f ON f.code=a.code ORDER BY CAST(a.code AS INTEGER),a.code"""),
    ("invoices", "Customer invoices and what is still owed", DOCUMENTS.format(party="Customer", kind="invoice")),
    ("bills", "Vendor bills and what is still owed", DOCUMENTS.format(party="Vendor", kind="bill")),
    ("items", "What each invoice and bill was for", f"""SELECT i.document "Invoice or bill entry", d.kind "Kind", d.number "Number",
        i.description "Description", i.code "Account code", {NUMBER} "Quantity", i.price "$Unit price", {AMOUNT} "$Amount",
        CASE WHEN i.taxable THEN 'Yes' ELSE '' END "Taxable" FROM document_items i JOIN documents d ON d.id=i.document ORDER BY i.document,i.rowid"""),
    ("bill-orders", "The Purchasing Manager order line each bill item was for", """SELECT o.document "Bill entry", d.number "Number",
        o.item+1 "Item", o.purchase_order "Order", o.line "Order line" FROM bill_orders o JOIN documents d ON d.id=o.document ORDER BY o.document,o.item"""),
    ("invoice-shipments", "The Shipping & Receiving shipment line each invoice item was for", """SELECT s.document "Invoice entry", d.number "Number",
        s.item+1 "Item", s.shipment "Shipment", s.line "Shipment line" FROM invoice_shipments s JOIN documents d ON d.id=s.document ORDER BY s.document,s.item"""),
    ("return-credits", "Shipped units each credit was for", """SELECT r.credit "Credit entry", r.item+1 "Item", r.quantity "Quantity returned"
        FROM return_credits r ORDER BY r.credit,r.item"""),
    ("closed-shipments", "Shipments that need no invoice or credit, and why", """SELECT shipment "Shipment", to_invoice "Units not invoiced",
        to_credit "Units not credited", reason "Reason", closed "Closed (UTC)" FROM closed_shipments ORDER BY shipment"""),
    ("payments", "Payments of invoices and bills. A payment that covers several has a row for each", """SELECT p.id "Entry", j.day "Date",
        p.document "Invoice or bill entry", d.kind "Kind", d.number "Number", p.code "Cash account", p.cents "$Amount", coalesce(p.reference,'') "Reference"
        FROM payments p JOIN journal j ON j.id=p.id JOIN documents d ON d.id=p.document ORDER BY j.day,p.id,p.document"""),
    ("jobs", "Jobs", """SELECT j.id "Job", j.name "Name", coalesce(c.name,'') "Customer", CASE WHEN j.active THEN 'Yes' ELSE '' END "Active"
        FROM jobs j LEFT JOIN contacts c ON c.id=j.contact ORDER BY j.name,j.id"""),
    ("entry-jobs", "Which job each entry is on. Voids, credits and reversals follow the entry they correct", """SELECT e.entry "Entry", j.name "Job"
        FROM entry_jobs e JOIN jobs j ON j.id=e.job ORDER BY e.entry"""),
    ("budgets", "Budgets for one account and period", """SELECT b.code "Account code", a.name "Account", b.start "From", b.end "Through",
        b.cents "$Budget", CASE WHEN b.shared THEN 'Yes' ELSE '' END "Shared with other apps" FROM budgets b JOIN accounts a ON a.code=b.code ORDER BY b.start,b.end,b.code"""),
    ("reversals", "Entries that were mistakes and the entry that cancelled each one", 'SELECT entry "Entry", id "Reversed by" FROM reversals ORDER BY id'),
    ("undone-payments", "Payments that were reversed. They aren't in payments.csv", """SELECT p.id "Entry", j.day "Date", d.kind "Kind",
        d.number "Number", d.party "Customer or vendor", p.code "Account code", p.cents "$Amount", coalesce(p.reference,'') "Reference"
        FROM undone_payments p JOIN journal j ON j.id=p.id JOIN documents d ON d.id=p.document ORDER BY j.day,p.id,p.document"""),
    ("credits", "Credits and refunds", """SELECT c.id "Entry", j.day "Date", c.document "Invoice or bill entry", d.kind "Kind", d.number "Number",
        c.reason "Reason", c.cents "$Credit", c.tax "$Sales tax in credit", c.refund "$Refund", coalesce(c.refund_entry,'') "Refund entry",
        coalesce(c.code,'') "Refund account" FROM credits c JOIN journal j ON j.id=c.id JOIN documents d ON d.id=c.document ORDER BY j.day,c.id"""),
    ("credit-items", "Which items each credit was for. Item 1 is the first on the invoice or bill", """SELECT credit "Credit entry", item+1 "Item",
        cents "$Amount" FROM credit_items ORDER BY credit,item"""),
    ("receipts", "Files attached to invoices and bills. They are in the receipts folder", """SELECT r.document "Invoice or bill entry", d.kind "Kind",
        d.number "Number", r.name "Name", 'receipts/'||r.id||'-'||r.name "File", r.size "Bytes" FROM receipts r JOIN documents d ON d.id=r.document ORDER BY r.id"""),
    ("emails", "Invoices, estimates and statements emailed from Ledger", """SELECT e.kind "Kind", coalesce(d.number,s.number,c.name) "Number or customer",
        e.recipient "To", e.sent "Sent (UTC)" FROM emails e LEFT JOIN documents d ON e.kind='invoice' AND d.id=e.item
        LEFT JOIN estimates s ON e.kind='estimate' AND s.id=e.item LEFT JOIN contacts c ON e.kind='statement' AND c.id=e.item ORDER BY e.id"""),
    ("estimates", "Estimates and the invoice each one became", """SELECT e.id "Estimate", e.number "Number", e.party "Customer", e.day "Date",
        coalesce(e.expires,'') "Valid until", e.total-e.tax "$Before tax", coalesce(e.tax_name,'') "Sales tax rate", e.tax "$Sales tax", e.total "$Total",
        CASE WHEN e.document IS NOT NULL THEN 'Invoiced' WHEN e.declined THEN 'Declined' ELSE 'Open' END "Status", coalesce(e.document,'') "Invoice entry"
        FROM estimates e ORDER BY e.day,e.id"""),
    ("estimate-items", "What each estimate lists", f"""SELECT estimate "Estimate", description "Description", code "Account code", {NUMBER} "Quantity",
        price "$Unit price", {AMOUNT} "$Amount", CASE WHEN taxable THEN 'Yes' ELSE '' END "Taxable" FROM estimate_items ORDER BY estimate,rowid"""),
    ("contacts", "Customers and vendors", """SELECT name "Name", kind "Kind", email "Email", phone "Phone", address "Address",
        coalesce(terms,'') "Payment terms (days)", CASE WHEN exempt THEN 'Yes' ELSE '' END "Tax exempt",
        CASE WHEN contractor THEN 'Yes' ELSE '' END "1099 contractor", CASE WHEN active THEN 'Yes' ELSE '' END "Active",
        coalesce(vendor,'') "Purchasing Manager number", coalesce(customer,'') "Shipping customer number" FROM contacts ORDER BY kind,name,id"""),
    ("tax-rates", "Sales tax rates", """SELECT name "Name", rate/10000.0 "Percent", CASE WHEN active THEN 'Yes' ELSE '' END "Active"
        FROM tax_rates ORDER BY id"""),
    ("bank-statements", "Imported bank statements", """SELECT id "Statement", code "Account code", start "From", end "Through",
        opening "$Opening balance", ending "$Ending balance", coalesce(finished,'') "Reconciled (UTC)" FROM statements ORDER BY code,start"""),
    ("bank-transactions", "Bank transactions and the entry each one matched", """SELECT id "Bank transaction", statement "Statement", day "Date",
        memo "Description", ref "Transaction ID", cents "$Amount", coalesce(entry,'') "Matched entry" FROM bank_rows ORDER BY day,id"""),
    ("opening-items", "Entries that cleared the bank before the first statement", 'SELECT statement "Statement", entry "Entry" FROM opening_items ORDER BY 1,2'),
    ("business", "Details printed on invoices", 'SELECT name "Name", address "Address", email "Email", phone "Phone", payment "How to pay" FROM letterhead'),
    ("closed-books", "The date the books are closed through", 'SELECT through "Closed through" FROM closed_books'),
)
# The change history names people and is in the backups, which only owners can download.
LEFT_OUT = {"audit"}
SHOWN = {"journal", "lines", "accounts", "flow_roles", "opening_entries", "documents", "document_items", "payments", "credits", "credit_items",
         "contacts", "tax_rates", "statements", "bank_rows", "opening_items", "letterhead", "closed_books", "estimates", "estimate_items",
         "receipts", "bill_orders", "invoice_shipments", "return_credits", "closed_shipments", "reversals", "undone_payments", "jobs", "entry_jobs", "emails", "budgets"}


def cell(value):
    """Text that a spreadsheet could run as a formula gets an apostrophe in front, as in the report downloads."""
    return "'" + value if isinstance(value, str) and re.match(r"\s*[=+@-]", value) else value


def dollars(cents):
    return f"{'-' if cents < 0 else ''}{abs(cents) // 100}.{abs(cents) % 100:02}"


def sheet(db, query):
    output, rows = StringIO(newline=""), db.execute(query)
    names = [column[0] for column in rows.description]
    writer = csv.writer(output)
    writer.writerow([name.lstrip("$") for name in names])
    count = 0
    for count, row in enumerate(rows, 1):
        writer.writerow([dollars(v) if name[0] == "$" else cell(v) for name, v in zip(names, row)])
    return "\ufeff" + output.getvalue(), count


def books(db):
    """The ZIP file, open for reading. It is on disk because receipts can be larger than memory."""
    output, contents = TemporaryFile(), []
    with db, ZipFile(output, "w", ZIP_DEFLATED) as archive:
        db.execute("BEGIN")  # Every file comes from the same moment.
        for name, about, query in SHEETS:
            text, count = sheet(db, query)
            archive.writestr(name + ".csv", text)
            contents.append(f"{name}.csv ({count:,}): {about}.")
        # Anything a newer feature stores is still included, as it is kept.
        tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT GLOB 'sqlite_*'")}
        for table in sorted(tables - SHOWN - LEFT_OUT):
            text, count = sheet(db, f'SELECT * FROM "{table}"')
            archive.writestr(f"other/{table}.csv", text)
            contents.append(f"other/{table}.csv ({count:,}): As Ledger stores it, with amounts in cents.")
        _, lost = receipts.pack(db, archive)
        if lost:
            contents.append(f"Files that could not be found: {lost}. Restoring a backup can bring them back.")
        total = db.execute("SELECT coalesce(sum(cents),0) FROM lines WHERE cents>0").fetchone()[0]
        archive.writestr("README.txt", "\r\n".join([
            f"Books exported from Ledger on {date.today().isoformat()}. Amounts are US dollars. Files open in any spreadsheet.",
            f"Debits and credits in journal.csv each add up to {dollars(total)}.",
            "Text that starts with =, +, - or @ has an apostrophe in front so a spreadsheet doesn't run it.",
            "The change history isn't here. An owner can download it in a backup.", "", *contents, ""]))
    output.seek(0)
    return output
